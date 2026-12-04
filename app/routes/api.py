import os
from functools import wraps
from typing import Any, Callable, Optional, Tuple

from flask import Blueprint, current_app, g, jsonify, request, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app import db
from app.models import (
    Collection,
    Donation,
    DonationRequest,
    Notification,
    Organization,
    User,
    WorkflowEvent,
)
from app.services.ai_service import query_rag_assistant, suggest_food_metadata
from app.services.automation_service import process_n8n_inbound_action
from app.services.donation_service import (
    create_donation,
    decide_request,
    request_donation,
    update_donation_status,
)
from app.services.matching_service import match_ngos

api = Blueprint("api", __name__)


def _token_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="foodbridge-auth")


def _generate_token(user: User) -> str:
    return _token_serializer().dumps({"user_id": user.id, "role": user.role})


def _current_user() -> Optional[User]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        try:
            payload = _token_serializer().loads(token, max_age=86400 * 7)
            user = db.session.get(User, payload.get("user_id"))
            if user and user.is_active:
                return user
        except (BadSignature, SignatureExpired):
            return None

    uid = session.get("user_id")
    if uid:
        user = db.session.get(User, uid)
        if user and user.is_active:
            return user
    return None


def _json_response(
    success: bool, message: str, data: Any = None, status: int = 200
) -> Tuple[Any, int]:
    return jsonify({"success": success, "message": message, "data": data}), status


def auth_required(*roles: str) -> Callable:
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            user = _current_user()
            if not user:
                return _json_response(False, "Authentication required.", None, 401)
            if roles and user.role not in roles:
                return _json_response(
                    False, f"Access denied for role '{user.role}'.", None, 403
                )
            g.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


@api.route("/health", methods=["GET"])
def health():
    return jsonify({
        "project": "FoodBridge - AI Food Donation & Distribution Network",
        "status": "Running Successfully",
        "version": "2.0",
        "features": {
            "rag": "local-tfidf-rag"
            + ("+llm" if os.getenv("LLM_API_KEY", "").strip() else ""),
            "n8n_webhook_configured": bool(os.getenv("N8N_WEBHOOK_URL", "").strip()),
            "mcp_server": "mcp_server.py",
        },
        "counts": {
            "users": User.query.count(),
            "donations": Donation.query.count(),
            "verified_ngos": Organization.query.filter_by(verification_status="verified").count(),
        },
    })


@api.route("/auth/register", methods=["POST"])
def register():
    payload = request.get_json(silent=True) or {}
    full_name = (payload.get("full_name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    role = (payload.get("role") or "donor").strip().lower()

    if not full_name or not email or len(password) < 6:
        return _json_response(
            False, "Full name, valid email, and password (min 6 chars) are required.", None, 400
        )
    if role not in ("donor", "ngo", "volunteer"):
        return _json_response(False, "Role must be donor, ngo, or volunteer.", None, 400)
    if User.query.filter_by(email=email).first():
        return _json_response(False, "An account with this email already exists.", None, 409)

    user = User(
        full_name=full_name,
        email=email,
        phone=(payload.get("phone") or "").strip(),
        role=role,
        address=(payload.get("address") or "Nagpur").strip(),
        city=(payload.get("city") or "Nagpur").strip(),
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()

    if role == "ngo":
        org = Organization(
            user_id=user.id,
            organization_name=(payload.get("organization_name") or full_name).strip(),
            address=(payload.get("address") or "Nagpur").strip(),
            city=(payload.get("city") or "Nagpur").strip(),
            food_needs=(payload.get("food_needs") or "Cooked Meals, Bakery, Fruits").strip(),
            capacity_servings=int(payload.get("capacity_servings") or 50),
            verification_status="pending",
            contact_person=full_name,
        )
        db.session.add(org)

    db.session.commit()
    session["user_id"] = user.id
    token = _generate_token(user)
    return _json_response(
        True,
        "Account registered successfully.",
        {"user": user.to_dict(include_private=True), "token": token},
        201,
    )


@api.route("/auth/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return _json_response(False, "Invalid email or password.", None, 401)
    if not user.is_active:
        return _json_response(False, "Account is deactivated.", None, 403)

    session["user_id"] = user.id
    token = _generate_token(user)
    return _json_response(
        True,
        "Logged in successfully.",
        {"user": user.to_dict(include_private=True), "token": token},
    )


@api.route("/auth/logout", methods=["POST"])
def logout():
    session.pop("user_id", None)
    return _json_response(True, "Logged out successfully.")


@api.route("/auth/me", methods=["GET"])
def me():
    user = _current_user()
    if not user:
        return _json_response(False, "Not signed in.", None, 401)
    return _json_response(True, "Current user loaded.", user.to_dict(include_private=True))


@api.route("/donations", methods=["GET"])
def list_donations():
    user = _current_user()
    category = (request.args.get("category") or "").strip()
    status = (request.args.get("status") or "").strip()
    search = (request.args.get("q") or "").strip().lower()

    query = Donation.query.order_by(Donation.created_at.desc())
    if category:
        query = query.filter_by(category=category)
    if status:
        query = query.filter_by(status=status)

    items = []
    for donation in query.all():
        if donation.is_expired():
            donation.status = "Expired"
            db.session.commit()
        if search and search not in f"{donation.title} {donation.description} {donation.city}".lower():
            continue
        can_see_contact = bool(
            user and (user.role == "admin" or user.id == donation.donor_id)
        )
        items.append(donation.to_dict(include_contact=can_see_contact))

    return _json_response(True, "Donations retrieved.", items)


@api.route("/donations", methods=["POST"])
@auth_required("donor", "admin")
def publish_donation():
    payload = request.get_json(silent=True) or {}
    donation, err = create_donation(g.current_user, payload)
    if err:
        return _json_response(False, err, None, 400)
    return _json_response(
        True,
        "Donation created successfully.",
        donation.to_dict(include_contact=True),
        201,
    )


@api.route("/donations/<int:donation_id>", methods=["GET"])
def get_donation(donation_id: int):
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return _json_response(False, "Donation not found.", None, 404)
    user = _current_user()
    include_contact = bool(user and (user.role in ("admin", "volunteer") or user.id == donation.donor_id))
    data = donation.to_dict(include_contact=include_contact)
    if user and (user.id == donation.donor_id or user.role == "admin"):
        data["requests"] = [r.to_dict() for r in donation.requests]
    return _json_response(True, "Donation loaded.", data)


@api.route("/donations/<int:donation_id>/requests", methods=["POST"])
@auth_required("ngo", "admin")
def submit_request(donation_id: int):
    payload = request.get_json(silent=True) or {}
    req, err = request_donation(donation_id, g.current_user, payload)
    if err:
        return _json_response(False, err, None, 400)
    return _json_response(True, "Request submitted successfully.", req.to_dict(), 201)


@api.route("/requests/my", methods=["GET"])
@auth_required()
def my_requests():
    user = g.current_user
    if user.role == "ngo":
        reqs = DonationRequest.query.filter_by(receiver_id=user.id).order_by(
            DonationRequest.created_at.desc()
        ).all()
    elif user.role == "donor":
        reqs = (
            DonationRequest.query.join(Donation)
            .filter(Donation.donor_id == user.id)
            .order_by(DonationRequest.created_at.desc())
            .all()
        )
    else:
        reqs = DonationRequest.query.order_by(DonationRequest.created_at.desc()).all()
    return _json_response(True, "Requests loaded.", [r.to_dict() for r in reqs])


@api.route("/requests/<int:request_id>", methods=["PATCH"])
@auth_required()
def update_request(request_id: int):
    payload = request.get_json(silent=True) or {}
    action = (payload.get("action") or "").strip().lower()
    req, err = decide_request(request_id, action, g.current_user)
    if err:
        return _json_response(False, err, None, 400)
    return _json_response(True, f"Request {action}ed.", req.to_dict())


@api.route("/donations/<int:donation_id>/status", methods=["PATCH"])
@auth_required()
def change_donation_status(donation_id: int):
    payload = request.get_json(silent=True) or {}
    new_status = (payload.get("status") or "").strip()
    pickup_code = (payload.get("pickup_code") or "").strip()
    donation, err = update_donation_status(
        donation_id, new_status, g.current_user, pickup_code=pickup_code
    )
    if err:
        return _json_response(False, err, None, 400)
    return _json_response(
        True,
        f"Donation status updated to {new_status}.",
        donation.to_dict(include_contact=True),
    )


@api.route("/matches/<int:donation_id>", methods=["GET"])
def smart_matches(donation_id: int):
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return _json_response(False, "Donation not found.", None, 404)
    ngos = Organization.query.filter_by(verification_status="verified").all()
    ranked = match_ngos(donation, ngos, verified_only=True)
    return _json_response(
        True,
        "Smart NGO matches computed.",
        {"donation_id": donation.id, "donation_title": donation.title, "matches": ranked},
    )


@api.route("/ai/suggest-category", methods=["POST"])
def ai_suggest_category():
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    if not title:
        return _json_response(False, "Food title is required for AI suggestion.", None, 400)
    suggestion = suggest_food_metadata(
        title=title,
        description=payload.get("description") or "",
        storage_note=payload.get("storage_note") or "",
    )
    return _json_response(True, "AI RAG metadata suggested.", suggestion)


@api.route("/ai/rag-query", methods=["POST"])
def ai_rag_query():
    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()
    if not question:
        return _json_response(False, "Question is required.", None, 400)
    result = query_rag_assistant(question, top_k=3, include_live_db=True)
    return _json_response(True, "RAG response generated.", result)


@api.route("/ngos", methods=["GET"])
def list_ngos():
    user = _current_user()
    is_admin = bool(user and user.role == "admin")
    orgs = Organization.query.order_by(Organization.created_at.desc()).all()
    return _json_response(
        True, "NGOs loaded.", [o.to_dict(include_private=is_admin) for o in orgs]
    )


@api.route("/admin/ngos/<int:org_id>/verify", methods=["PATCH"])
@auth_required("admin")
def verify_ngo(org_id: int):
    org = db.session.get(Organization, org_id)
    if not org:
        return _json_response(False, "Organization not found.", None, 404)
    payload = request.get_json(silent=True) or {}
    status = (payload.get("verification_status") or "verified").strip().lower()
    if status not in ("verified", "rejected", "pending"):
        return _json_response(False, "Invalid verification status.", None, 400)
    org.verification_status = status
    db.session.add(
        Notification(
            user_id=org.user_id,
            title="Organization Verification Update",
            message=f"{org.organization_name} verification status is now: {status}.",
            type="info",
        )
    )
    db.session.commit()
    return _json_response(
        True, f"Organization marked {status}.", org.to_dict(include_private=True)
    )


@api.route("/admin/summary", methods=["GET"])
def admin_summary():
    total_servings = db.session.query(
        db.func.coalesce(db.func.sum(Donation.servings), 0)
    ).scalar()
    completed_servings = (
        db.session.query(db.func.coalesce(db.func.sum(Donation.servings), 0))
        .filter(Donation.status == "Completed")
        .scalar()
    )
    return _json_response(
        True,
        "Platform summary loaded.",
        {
            "total_users": User.query.count(),
            "verified_ngos": Organization.query.filter_by(verification_status="verified").count(),
            "pending_ngos": Organization.query.filter_by(verification_status="pending").count(),
            "total_donations": Donation.query.count(),
            "active_donations": Donation.query.filter(
                Donation.status.in_(["Available", "Requested", "Accepted", "Pickup Scheduled"])
            ).count(),
            "completed_donations": Donation.query.filter_by(status="Completed").count(),
            "pending_requests": DonationRequest.query.filter_by(status="Pending").count(),
            "total_servings": int(total_servings or 0),
            "completed_servings": int(completed_servings or 0),
            "collections": Collection.query.count(),
            "workflow_events": WorkflowEvent.query.count(),
        },
    )


@api.route("/collections", methods=["GET"])
@auth_required()
def list_collections():
    items = Collection.query.order_by(Collection.scheduled_at.desc()).all()
    return _json_response(True, "Collections loaded.", [c.to_dict() for c in items])


@api.route("/notifications", methods=["GET"])
@auth_required()
def get_notifications():
    notes = (
        Notification.query.filter_by(user_id=g.current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(20)
        .all()
    )
    return _json_response(True, "Notifications loaded.", [n.to_dict() for n in notes])


@api.route("/notifications/read", methods=["POST"])
@auth_required()
def mark_notifications_read():
    Notification.query.filter_by(user_id=g.current_user.id, is_read=False).update(
        {"is_read": True}
    )
    db.session.commit()
    return _json_response(True, "Notifications marked as read.")


@api.route("/automation/events", methods=["GET"])
def automation_events():
    events = WorkflowEvent.query.order_by(WorkflowEvent.created_at.desc()).limit(20).all()
    return _json_response(True, "Workflow events loaded.", [e.to_dict() for e in events])


@api.route("/automation/run-expiry-check", methods=["POST"])
def trigger_expiry_check():
    result = process_n8n_inbound_action("expire_overdue_donations", {"source": "manual-dashboard"})
    return _json_response(True, "Expiry automation check executed.", result)


@api.route("/webhooks/n8n", methods=["POST"])
def n8n_inbound_webhook():
    expected_secret = current_app.config.get("N8N_WEBHOOK_SECRET", "foodbridge-n8n-secret")
    provided_secret = request.headers.get("X-FoodBridge-Secret", "")
    if expected_secret and provided_secret != expected_secret:
        return _json_response(False, "Invalid n8n webhook secret.", None, 403)
    payload = request.get_json(silent=True) or {}
    action = (payload.get("action") or "expire_overdue_donations").strip()
    result = process_n8n_inbound_action(action, payload.get("data") or {})
    return _json_response(True, "n8n webhook processed.", result)
