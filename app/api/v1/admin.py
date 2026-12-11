from typing import Dict
from flask import Blueprint, g, request

from app import db
from app.models import (
    AuditLog,
    Complaint,
    DistributionRecord,
    Donation,
    DonationRequest,
    DonorProfile,
    Notification,
    Organization,
    PickupAssignment,
    User,
    WorkflowEvent,
)
from app.services.automation_service import process_n8n_inbound_action
from app.services.donation_service import log_audit
from app.utils.responses import error_response, ok_response
from app.utils.security import auth_required

admin_bp = Blueprint("api_v1_admin", __name__, url_prefix="/admin")


@admin_bp.route("/ngos/<int:org_id>/verify", methods=["PATCH"])
@auth_required("admin")
def verify_ngo(org_id: int):
    org = db.session.get(Organization, org_id)
    if not org:
        return error_response("NOT_FOUND", "Organization not found.", 404)
    payload = request.get_json(silent=True) or {}
    status = (payload.get("verification_status") or "verified").strip().lower()
    note = (payload.get("note") or "").strip()
    if status not in ("verified", "rejected", "pending"):
        return error_response("VALIDATION_ERROR", "Invalid verification status.", 400)
    old = org.verification_status
    org.verification_status = status
    org.verification_note = note
    log_audit(g.current_user.id, "ngo_verification", "organization", org.id, old, status, note or org.organization_name)
    db.session.add(
        Notification(
            user_id=org.user_id,
            title="Organization Verification Update",
            message=f"{org.organization_name} verification status updated to: {status}." + (f" Note: {note}" if note else ""),
            type="info",
        )
    )
    db.session.commit()
    return ok_response(org.to_dict(include_private=True))


@admin_bp.route("/donors/<int:donor_profile_id>/verify", methods=["PATCH"])
@auth_required("admin")
def verify_donor_profile(donor_profile_id: int):
    dp = db.session.get(DonorProfile, donor_profile_id)
    if not dp:
        return error_response("NOT_FOUND", "Donor profile not found.", 404)
    payload = request.get_json(silent=True) or {}
    status = (payload.get("verification_status") or "verified").strip().lower()
    note = (payload.get("note") or "").strip()
    if status not in ("verified", "rejected", "pending"):
        return error_response("VALIDATION_ERROR", "Invalid status.", 400)
    old = dp.verification_status
    dp.verification_status = status
    dp.verification_note = note
    log_audit(g.current_user.id, "donor_verification", "donor_profile", dp.id, old, status, note or dp.business_name)
    db.session.add(
        Notification(
            user_id=dp.user_id,
            title="Donor Verification Update",
            message=f"Your donor profile ({dp.business_name}) is now: {status}." + (f" Note: {note}" if note else ""),
            type="info",
        )
    )
    db.session.commit()
    return ok_response(dp.to_dict(include_private=True))


@admin_bp.route("/users", methods=["GET"])
@auth_required("admin")
def list_users():
    users = User.query.order_by(User.created_at.desc()).all()
    return ok_response([u.to_dict(include_private=True) for u in users])


@admin_bp.route("/users/<int:user_id>/suspend", methods=["PATCH"])
@auth_required("admin")
def toggle_suspend(user_id: int):
    u = db.session.get(User, user_id)
    if not u:
        return error_response("NOT_FOUND", "User not found.", 404)
    if u.id == g.current_user.id:
        return error_response("FORBIDDEN", "Cannot suspend your own admin account.", 400)
    payload = request.get_json(silent=True) or {}
    u.is_suspended = bool(payload.get("is_suspended", not u.is_suspended))
    log_audit(g.current_user.id, "user_suspension", "user", u.id, "", "suspended" if u.is_suspended else "active", u.email)
    db.session.commit()
    return ok_response(u.to_dict(include_private=True))


@admin_bp.route("/audit-logs", methods=["GET"])
@auth_required("admin")
def audit_logs():
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(50).all()
    return ok_response([a.to_dict() for a in logs])


@admin_bp.route("/summary", methods=["GET"])
def summary():
    total_servings = db.session.query(db.func.coalesce(db.func.sum(Donation.servings), 0)).scalar()
    completed_servings = (
        db.session.query(db.func.coalesce(db.func.sum(Donation.servings), 0))
        .filter(Donation.status == "Completed")
        .scalar()
    )
    categories: Dict[str, int] = {}
    for d in Donation.query.all():
        categories[d.category] = categories.get(d.category, 0) + 1
    return ok_response({
        "total_users": User.query.count(),
        "verified_ngos": Organization.query.filter_by(verification_status="verified").count(),
        "pending_ngos": Organization.query.filter_by(verification_status="pending").count(),
        "pending_donors": DonorProfile.query.filter_by(verification_status="pending").count(),
        "total_donations": Donation.query.count(),
        "active_donations": Donation.query.filter(Donation.status.in_(["Available", "Requested", "Accepted", "Pickup Scheduled"])).count(),
        "completed_donations": Donation.query.filter_by(status="Completed").count(),
        "pending_requests": DonationRequest.query.filter_by(status="Pending").count(),
        "open_complaints": Complaint.query.filter_by(status="Open").count(),
        "total_servings": int(total_servings or 0),
        "completed_servings": int(completed_servings or 0),
        "pickups": PickupAssignment.query.count(),
        "distributions": DistributionRecord.query.count(),
        "workflow_events": WorkflowEvent.query.count(),
        "category_breakdown": categories,
    })


@admin_bp.route("/run-expiry-check", methods=["POST"])
@auth_required("admin")
def run_expiry_check():
    res = process_n8n_inbound_action("expire_overdue_donations", {"source": "admin-dashboard"})
    return ok_response(res)
