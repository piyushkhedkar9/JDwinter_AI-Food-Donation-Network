import json
import os
from datetime import datetime
from typing import Any, Dict

import requests

from app import db
from app.models import Donation, Notification, StatusHistory, WorkflowEvent


def emit_n8n_event(event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Emit a lifecycle event to n8n webhook (if configured) and record audit trail."""
    target_url = os.getenv("N8N_WEBHOOK_URL", "").strip()
    secret = os.getenv("N8N_WEBHOOK_SECRET", "foodbridge-n8n-secret")
    enriched_payload = {
        "event": event_type,
        "timestamp": datetime.utcnow().isoformat(),
        "data": payload,
    }
    serialized = json.dumps(enriched_payload)

    delivery_status = "queued_local"
    response_code = None

    if target_url:
        try:
            resp = requests.post(
                target_url,
                json=enriched_payload,
                headers={"X-FoodBridge-Secret": secret},
                timeout=2,
            )
            response_code = resp.status_code
            delivery_status = "sent" if 200 <= resp.status_code < 300 else "failed"
        except Exception:
            delivery_status = "failed"

    event = WorkflowEvent(
        event_type=event_type,
        payload_json=serialized,
        target_url=target_url or "local://n8n-audit",
        delivery_status=delivery_status,
        response_code=response_code,
    )
    db.session.add(event)
    db.session.commit()
    return event.to_dict()


def process_n8n_inbound_action(action: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Handle inbound automation actions triggered by an n8n workflow."""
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
                StatusHistory(
                    entity_type="donation",
                    entity_id=donation.id,
                    old_status=old_status,
                    new_status="Expired",
                    note="Auto-expired by n8n deadline monitor",
                )
            )
            db.session.add(
                Notification(
                    user_id=donation.donor_id,
                    title="Donation Expired",
                    message=f"Donation '{donation.title}' passed its pickup deadline.",
                    type="warning",
                )
            )
            expired_ids.append(donation.id)
        db.session.commit()
        result["expired_count"] = len(expired_ids)
        result["expired_ids"] = expired_ids

    elif action == "notify_user":
        user_id = data.get("user_id")
        if user_id:
            db.session.add(
                Notification(
                    user_id=int(user_id),
                    title=data.get("title", "FoodBridge Automation Alert"),
                    message=data.get("message", "Update from n8n workflow"),
                    type=data.get("type", "automation"),
                )
            )
            db.session.commit()
            result["notified_user_id"] = int(user_id)
    else:
        result["note"] = "Action logged"

    db.session.add(
        WorkflowEvent(
            event_type=f"inbound.{action}",
            payload_json=json.dumps(data or {}),
            target_url="inbound://api/webhooks/n8n",
            delivery_status="inbound",
            response_code=200,
        )
    )
    db.session.commit()
    return result
