import json
import os
from datetime import datetime
from typing import Any, Dict

import requests

from app import db
from app.models import AuditLog, Donation, Notification, WorkflowEvent

WORKFLOW_MAP = {
    "donation.created": "1-new-donation-notification",
    "donation.nearby_ngos": "2-nearby-ngo-notification",
    "donation.requested": "3-ngo-request-notification",
    "request.decided": "4-donor-decision-notification",
    "pickup.reminder": "5-pickup-reminder",
    "delivery.completed": "6-delivery-completion-notification",
    "donation.expiry_sweep": "7-expiry-reminder-sweep",
}


def emit_n8n_event(event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Emit a lifecycle event to n8n webhook (if configured) and record WorkflowEvent."""
    target_url = os.getenv("N8N_WEBHOOK_URL", "").strip()
    secret = os.getenv("N8N_WEBHOOK_SECRET", "foodbridge-n8n-secret")
    workflow_name = WORKFLOW_MAP.get(event_type, "foodbridge-automation")
    enriched = {
        "event": event_type,
        "workflow": workflow_name,
        "timestamp": datetime.utcnow().isoformat(),
        "data": payload,
    }
    serialized = json.dumps(enriched)
    delivery_status = "queued_local"
    response_code = None

    if target_url:
        try:
            resp = requests.post(
                target_url,
                json=enriched,
                headers={"X-FoodBridge-Secret": secret},
                timeout=2,
            )
            response_code = resp.status_code
            delivery_status = "sent" if 200 <= resp.status_code < 300 else "failed"
        except Exception:
            delivery_status = "failed"

    event = WorkflowEvent(
        event_type=event_type,
        workflow_name=workflow_name,
        payload_json=serialized,
        target_url=target_url or "local://n8n-workflow-bus",
        delivery_status=delivery_status,
        response_code=response_code,
    )
    db.session.add(event)
    db.session.commit()
    return event.to_dict()


def process_n8n_inbound_action(action: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Process inbound n8n HTTP Request webhook actions."""
    now = datetime.utcnow()
    result: Dict[str, Any] = {"action": action}

    if action == "expire_overdue_donations":
        candidates = Donation.query.filter(
            Donation.status.in_(["Available", "Requested"]),
            Donation.pickup_deadline < now,
        ).all()
        expired_ids = []
        for donation in candidates:
            old_status = donation.status
            donation.status = "Expired"
            db.session.add(
                AuditLog(
                    actor_id=None,
                    action="donation_expired",
                    entity_type="donation",
                    entity_id=donation.id,
                    old_status=old_status,
                    new_status="Expired",
                    details="Expired by n8n workflow #7 (expiry reminder sweep)",
                )
            )
            db.session.add(
                Notification(
                    user_id=donation.donor_id,
                    title="Donation Listing Expired",
                    message=f"'{donation.title}' passed its pickup deadline.",
                    type="warning",
                )
            )
            expired_ids.append(donation.id)
        db.session.commit()
        result["expired_count"] = len(expired_ids)
        result["expired_ids"] = expired_ids

    elif action == "send_pickup_reminder":
        donation_id = data.get("donation_id")
        if donation_id:
            donation = db.session.get(Donation, int(donation_id))
            if donation:
                db.session.add(
                    Notification(
                        user_id=donation.donor_id,
                        title="Pickup Reminder",
                        message=f"Reminder: scheduled pickup for '{donation.title}'.",
                        type="reminder",
                    )
                )
                db.session.commit()
                result["reminded_donation_id"] = donation.id

    elif action == "notify_user":
        user_id = data.get("user_id")
        if user_id:
            db.session.add(
                Notification(
                    user_id=int(user_id),
                    title=data.get("title", "FoodBridge Workflow Alert"),
                    message=data.get("message", "Automated update"),
                    type=data.get("type", "automation"),
                )
            )
            db.session.commit()
            result["notified_user_id"] = int(user_id)

    db.session.add(
        WorkflowEvent(
            event_type=f"inbound.{action}",
            workflow_name=WORKFLOW_MAP.get("donation.expiry_sweep", "n8n-inbound"),
            payload_json=json.dumps(data or {}),
            target_url="inbound://api/v1/webhooks/n8n",
            delivery_status="inbound",
            response_code=200,
        )
    )
    db.session.commit()
    return result
