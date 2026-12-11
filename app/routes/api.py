import csv
import io
import os
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from flask import Blueprint, Response, current_app, g, jsonify, make_response, request

from app import db, limiter
from app.models import (
    AIInteractionHistory,
    AIUsageLog,
    AuditLog,
    Beneficiary,
    Complaint,
    DistributionRecord,
    Donation,
    DonationRequest,
    DonorProfile,
    EmailToken,
    NGOProfile,
    Notification,
    Organization,
    PickupAssignment,
    RefreshToken,
    Review,
    User,
    VolunteerProfile,
    WorkflowEvent,
)
from app.services.automation_service import process_n8n_inbound_action
from app.services.donation_service import (
    claim_pickup_assignment,
    create_donation,
    decide_request,
    delete_donation,
    log_audit,
    request_donation,
    update_donation,
    update_donation_status,
)
from app.services.email_service import send_password_reset_email, send_verification_email
from app.services.matching_agent import haversine_km, recommend_ngos_for_donation
from app.services.openclaw_service import run_openclaw_assistant
from app.services.rag_service import query_rag, suggest_donation_ai_metadata
from app.utils.security import (
    auth_required,
    clear_auth_cookies,
    current_authenticated_user,
    generate_access_token,
    hash_token,
    issue_refresh_token,
    json_response,
    revoke_all_user_refresh_tokens,
    rotate_refresh_token,
    set_auth_cookies,
    validate_and_save_image,
    validate_password_strength,
    verify_csrf_for_cookie_auth,
)
from app.utils.validators import validate_coordinates, validate_email

api = Blueprint("api", __name__)


def _can_see_donation_contact(user: Optional[User], donation: Donation) -> bool:
    if not user:
        return False
    if user.role == "admin" or user.id == donation.donor_id:
        return True
    if donation.assignment and donation.assignment.volunteer_id == user.id:
        return True
    accepted = DonationRequest.query.filter_by(
        donation_id=donation.id, receiver_id=user.id, status="Accepted"
    ).first()
    return accepted is not None


@api.route("/health", methods=["GET"])
def health():
    return jsonify({
        "project": "FoodBridge - AI-Based Smart Food Donation & Distribution Network",
        "status": "Running Successfully",
        "version": "2.0",
        "api_prefix": "/api/v1",
        "database_dialect": db.engine.dialect.name,
        "ai_modules": {
            "rag": "vector-db+llm" if os.getenv("LLM_API_KEY", "").strip() else "local-vector-rag",
            "matching_agent": "enabled",
            "openclaw": "role-scoped",
            "mcp_server": "mcp_server.py",
            "n8n_configured": bool(os.getenv("N8N_WEBHOOK_URL", "").strip()),
        },
        "counts": {
            "users": User.query.count(),
            "donations": Donation.query.count(),
            "verified_ngos": Organization.query.filter_by(verification_status="verified").count(),
            "ai_usage_logs": AIUsageLog.query.count(),
        },
    })


# ---------------- AUTHENTICATION & PROFILES ----------------

@api.route("/auth/register", methods=["POST"])
@limiter.limit("10 per minute")
def register():
    payload = request.get_json(silent=True) or {}
    full_name = (payload.get("full_name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    role = (payload.get("role") or "donor").strip().lower()

    if not full_name or not validate_email(email):
        return json_response(False, "Full name and valid email address are required.", None, 400)

    pw_err = validate_password_strength(password, email)
    if pw_err:
        return json_response(False, pw_err, None, 400)

    if role not in ("donor", "ngo", "volunteer"):
        return json_response(False, "Role must be donor, ngo, or volunteer.", None, 400)

    if User.query.filter_by(email=email).first():
        return json_response(False, "An account with this email already exists.", None, 409)

    lat, lng, coord_err = validate_coordinates(payload.get("latitude"), payload.get("longitude"))
    if coord_err:
        return json_response(False, coord_err, None, 400)

    user = User(
        full_name=full_name,
        email=email,
        phone=(payload.get("phone") or "").strip(),
        role=role,
        email_verified=False,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()

    address = (payload.get("address") or "Nagpur").strip()
    city = (payload.get("city") or "Nagpur").strip()

    if role == "donor":
        db.session.add(
            DonorProfile(
                user_id=user.id,
                donor_type=(payload.get("donor_type") or "Restaurant").strip(),
                business_name=(payload.get("business_name") or full_name).strip(),
                license_number=(payload.get("license_number") or "").strip(),
                address=address,
                city=city,
                latitude=lat,
                longitude=lng,
                verification_status="pending",
            )
        )
    elif role == "ngo":
        org = Organization(
            user_id=user.id,
            organization_name=(payload.get("organization_name") or full_name).strip(),
            registration_no=(payload.get("registration_no") or "").strip(),
            address=address,
            city=city,
            latitude=lat,
            longitude=lng,
            verification_status="pending",
            contact_person=full_name,
        )
        db.session.add(org)
        db.session.flush()
        db.session.add(
            NGOProfile(
                user_id=user.id,
                organization_id=org.id,
                food_needs=(payload.get("food_needs") or "Cooked Meals, Bakery, Fruits").strip(),
                capacity_servings=int(payload.get("capacity_servings") or 50),
            )
        )
    elif role == "volunteer":
        db.session.add(
            VolunteerProfile(
                user_id=user.id,
                vehicle_type=(payload.get("vehicle_type") or "Two-Wheeler").strip(),
                service_area=(payload.get("service_area") or city).strip(),
                city=city,
                latitude=lat,
                longitude=lng,
                availability_status="Available",
            )
        )

    raw_verify_token = secrets.token_urlsafe(32)
    db.session.add(
        EmailToken(
            user_id=user.id,
            token_hash=hash_token(raw_verify_token),
            purpose="verify_email",
            expires_at=datetime.utcnow() + timedelta(hours=24),
        )
    )
    log_audit(user.id, "user_registered", "user", user.id, "", role, f"Registered {email}")
    db.session.commit()

    send_verification_email(user.email, user.full_name, raw_verify_token)
    return json_response(
        True,
        "Account registered. Please verify your email address before signing in.",
        {"user": user.to_dict(include_private=True)},
        201,
    )


@api.route("/auth/verify-email", methods=["POST"])
@limiter.limit("20 per minute")
def verify_email():
    payload = request.get_json(silent=True) or {}
    raw_token = (payload.get("token") or request.args.get("token") or "").strip()
    if not raw_token:
        return json_response(False, "Verification token is required.", None, 400)

    record = EmailToken.query.filter_by(
        token_hash=hash_token(raw_token), purpose="verify_email"
    ).first()
    if not record or record.used_at is not None or record.expires_at < datetime.utcnow():
        return json_response(False, "Verification token is invalid or expired.", None, 400)

    user = db.session.get(User, record.user_id)
    if not user:
        return json_response(False, "User not found.", None, 404)

    user.email_verified = True
    record.used_at = datetime.utcnow()
    log_audit(user.id, "email_verified", "user", user.id, "", "verified", user.email)
    db.session.commit()
    return json_response(True, "Email verified successfully. You may now sign in.")


@api.route("/auth/resend-verification", methods=["POST"])
@limiter.limit("3 per minute")
def resend_verification():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first() if email else None
    if user and not user.email_verified:
        raw_token = secrets.token_urlsafe(32)
        db.session.add(
            EmailToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                purpose="verify_email",
                expires_at=datetime.utcnow() + timedelta(hours=24),
            )
        )
        db.session.commit()
        send_verification_email(user.email, user.full_name, raw_token)
    return json_response(True, "If your account requires verification, a new link has been sent.")


@api.route("/auth/login", methods=["POST"])
@limiter.limit("15 per minute")
def login():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""

    user = User.query.filter_by(email=email).first()
    if not user:
        log_audit(None, "login_failed", "user", 0, "", "", f"Unknown email attempt: {email}")
        db.session.commit()
        return json_response(False, "Invalid email or password.", None, 401)

    if user.is_locked():
        return json_response(False, "Account temporarily locked due to failed attempts. Try again later.", None, 423)

    if not user.check_password(password):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= 5:
            user.locked_until = datetime.utcnow() + timedelta(minutes=15)
            log_audit(user.id, "account_locked", "user", user.id, "", "locked", "5 consecutive failed logins")
        else:
            log_audit(user.id, "login_failed", "user", user.id, "", "", "Invalid password")
        db.session.commit()
        return json_response(False, "Invalid email or password.", None, 401)

    if user.is_suspended or not user.is_active:
        return json_response(False, "Account is suspended or inactive.", None, 403)

    if user.role in ("donor", "ngo", "volunteer") and not user.email_verified:
        return json_response(False, "Please verify your email address before signing in.", None, 403)

    user.failed_login_attempts = 0
    user.locked_until = None
    access_token = generate_access_token(user)
    refresh_token = issue_refresh_token(user)
    log_audit(user.id, "user_login", "user", user.id, "", user.role, "Authenticated")
    db.session.commit()

    resp = make_response(
        jsonify({
            "success": True,
            "message": "Logged in successfully.",
            "data": {"user": user.to_dict(include_private=True), "token": access_token},
        }),
        200,
    )
    set_auth_cookies(resp, refresh_token)
    return resp


@api.route("/auth/refresh", methods=["POST"])
@limiter.limit("30 per minute")
def refresh():
    csrf_err = verify_csrf_for_cookie_auth()
    if csrf_err:
        return json_response(False, csrf_err, None, 403)

    raw_refresh = request.cookies.get("fb_refresh", "")
    user, new_refresh, err = rotate_refresh_token(raw_refresh)
    if err or not user or not new_refresh:
        resp = make_response(jsonify({"success": False, "message": err or "Unauthorized", "data": None}), 401)
        clear_auth_cookies(resp)
        return resp

    access_token = generate_access_token(user)
    resp = make_response(
        jsonify({
            "success": True,
            "message": "Token refreshed.",
            "data": {"token": access_token, "user": user.to_dict(include_private=True)},
        }),
        200,
    )
    set_auth_cookies(resp, new_refresh)
    return resp


@api.route("/auth/logout", methods=["POST"])
def logout():
    raw_refresh = request.cookies.get("fb_refresh", "")
    if raw_refresh:
        csrf_err = verify_csrf_for_cookie_auth()
        if csrf_err:
            return json_response(False, csrf_err, None, 403)
        rec = RefreshToken.query.filter_by(token_hash=hash_token(raw_refresh)).first()
        if rec and rec.revoked_at is None:
            rec.revoked_at = datetime.utcnow()
            db.session.commit()

    resp = make_response(jsonify({"success": True, "message": "Logged out successfully.", "data": None}), 200)
    clear_auth_cookies(resp)
    return resp


@api.route("/auth/forgot-password", methods=["POST"])
@limiter.limit("5 per minute")
def forgot_password():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    user = User.query.filter_by(email=email).first() if email else None
    if user:
        raw_token = secrets.token_urlsafe(32)
        db.session.add(
            EmailToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                purpose="reset_password",
                expires_at=datetime.utcnow() + timedelta(minutes=30),
            )
        )
        db.session.commit()
        send_password_reset_email(user.email, user.full_name, raw_token)
    return json_response(True, "If an account exists for that email, a password reset link has been sent.")


@api.route("/auth/reset-password", methods=["POST"])
@limiter.limit("10 per minute")
def reset_password():
    payload = request.get_json(silent=True) or {}
    raw_token = (payload.get("token") or "").strip()
    new_pw = payload.get("new_password") or ""
    if not raw_token:
        return json_response(False, "Reset token is required.", None, 400)

    record = EmailToken.query.filter_by(
        token_hash=hash_token(raw_token), purpose="reset_password"
    ).first()
    if not record or record.used_at is not None or record.expires_at < datetime.utcnow():
        return json_response(False, "Reset token is invalid or expired.", None, 400)

    user = db.session.get(User, record.user_id)
    if not user:
        return json_response(False, "User not found.", None, 404)

    pw_err = validate_password_strength(new_pw, user.email)
    if pw_err:
        return json_response(False, pw_err, None, 400)

    user.set_password(new_pw)
    user.failed_login_attempts = 0
    user.locked_until = None
    record.used_at = datetime.utcnow()
    revoke_all_user_refresh_tokens(user.id)
    log_audit(user.id, "password_reset", "user", user.id, "", "", "Password reset and all sessions revoked")
    db.session.commit()
    return json_response(True, "Password reset successfully. Please sign in with your new password.")


@api.route("/auth/me", methods=["GET"])
def me():
    user = current_authenticated_user()
    if not user:
        return json_response(False, "Not signed in.", None, 401)
    return json_response(True, "Current user loaded.", user.to_dict(include_private=True))


@api.route("/auth/password", methods=["PATCH"])
@auth_required()
def change_password():
    payload = request.get_json(silent=True) or {}
    current_pw = payload.get("current_password") or ""
    new_pw = payload.get("new_password") or ""
    if not g.current_user.check_password(current_pw):
        return json_response(False, "Current password is incorrect.", None, 400)
    pw_err = validate_password_strength(new_pw, g.current_user.email)
    if pw_err:
        return json_response(False, pw_err, None, 400)
    g.current_user.set_password(new_pw)
    revoke_all_user_refresh_tokens(g.current_user.id)
    log_audit(g.current_user.id, "password_changed", "user", g.current_user.id, "", "", "Password rotated")
    db.session.commit()
    return json_response(True, "Password updated securely.")


@api.route("/profile", methods=["PATCH"])
@auth_required()
def update_profile():
    payload = request.get_json(silent=True) or {}
    user = g.current_user
    if "full_name" in payload and (payload["full_name"] or "").strip():
        user.full_name = payload["full_name"].strip()
    if "phone" in payload:
        user.phone = (payload["phone"] or "").strip()

    lat, lng, coord_err = validate_coordinates(payload.get("latitude"), payload.get("longitude"))
    if coord_err:
        return json_response(False, coord_err, None, 400)

    if user.role == "donor" and user.donor_profile:
        p = user.donor_profile
        for field in ("donor_type", "business_name", "license_number", "address", "city"):
            if field in payload and payload[field] is not None:
                setattr(p, field, str(payload[field]).strip())
        if lat is not None:
            p.latitude, p.longitude = lat, lng

    elif user.role == "ngo":
        if user.organization:
            o = user.organization
            for field in ("organization_name", "registration_no", "address", "city", "contact_person"):
                if field in payload and payload[field] is not None:
                    setattr(o, field, str(payload[field]).strip())
            if lat is not None:
                o.latitude, o.longitude = lat, lng
        if user.ngo_profile:
            np = user.ngo_profile
            if "food_needs" in payload:
                np.food_needs = (payload["food_needs"] or "").strip()
            if "capacity_servings" in payload:
                np.capacity_servings = max(1, int(payload["capacity_servings"]))
            if "operating_hours" in payload:
                np.operating_hours = (payload["operating_hours"] or "").strip()

    elif user.role == "volunteer" and user.volunteer_profile:
        vp = user.volunteer_profile
        for field in ("vehicle_type", "service_area", "city", "availability_status"):
            if field in payload and payload[field] is not None:
                setattr(vp, field, str(payload[field]).strip())
        if lat is not None:
            vp.latitude, vp.longitude = lat, lng

    db.session.commit()
    return json_response(True, "Profile updated.", user.to_dict(include_private=True))


# ---------------- UPLOADS & DONATIONS ----------------

@api.route("/uploads/image", methods=["POST"])
@auth_required("donor", "admin")
def upload_image():
    file = request.files.get("image")
    url, err = validate_and_save_image(file)
    if err:
        return json_response(False, err, None, 400)
    return json_response(True, "Image uploaded securely.", {"image_url": url}, 201)


@api.route("/donations", methods=["GET"])
def list_donations():
    user = current_authenticated_user()
    category = (request.args.get("category") or "").strip()
    status = (request.args.get("status") or "").strip()
    search = (request.args.get("q") or "").strip().lower()
    mine_only = request.args.get("mine") == "1"

    lat_arg = request.args.get("lat")
    lng_arg = request.args.get("lng")
    max_km_arg = request.args.get("max_km")
    user_lat, user_lng, _ = validate_coordinates(lat_arg, lng_arg)
    max_km = float(max_km_arg) if max_km_arg else None

    query = Donation.query.order_by(Donation.created_at.desc())
    if mine_only and user:
        query = query.filter_by(donor_id=user.id)
    if category:
        query = query.filter_by(category=category)
    if status:
        query = query.filter_by(status=status)

    items = []
    for d in query.all():
        if d.is_expired():
            d.status = "Expired"
            db.session.commit()
        if search and search not in f"{d.title} {d.description} {d.city} {d.category}".lower():
            continue

        dist = haversine_km(user_lat, user_lng, d.latitude, d.longitude)
        if max_km is not None and dist is not None and dist > max_km:
            continue

        can_see_contact = _can_see_donation_contact(user, d)
        row = d.to_dict(include_contact=can_see_contact)
        row["distance_km"] = dist
        items.append(row)

    return json_response(True, "Donations loaded.", items)


@api.route("/donations", methods=["POST"])
@auth_required("donor", "admin")
def publish_donation():
    payload = request.get_json(silent=True) or {}
    donation, err = create_donation(g.current_user, payload)
    if err:
        status_code = 403 if "verified by an admin" in err else 400
        return json_response(False, err, None, status_code)
    return json_response(True, "Donation created successfully.", donation.to_dict(include_contact=True), 201)


@api.route("/donations/<int:donation_id>", methods=["GET"])
def get_donation(donation_id: int):
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return json_response(False, "Donation not found.", None, 404)
    user = current_authenticated_user()
    include_contact = _can_see_donation_contact(user, donation)
    data = donation.to_dict(include_contact=include_contact)
    if user and (user.id == donation.donor_id or user.role == "admin"):
        data["requests"] = [r.to_dict() for r in donation.requests]
    return json_response(True, "Donation details loaded.", data)


@api.route("/donations/<int:donation_id>", methods=["PATCH"])
@auth_required("donor", "admin")
def edit_donation(donation_id: int):
    payload = request.get_json(silent=True) or {}
    donation, err = update_donation(donation_id, g.current_user, payload)
    if err:
        return json_response(False, err, None, 400)
    return json_response(True, "Donation updated.", donation.to_dict(include_contact=True))


@api.route("/donations/<int:donation_id>", methods=["DELETE"])
@auth_required("donor", "admin")
def remove_donation(donation_id: int):
    ok, err = delete_donation(donation_id, g.current_user)
    if not ok:
        return json_response(False, err or "Delete failed", None, 400)
    return json_response(True, "Donation deleted.")


@api.route("/donations/<int:donation_id>/status", methods=["PATCH"])
@auth_required()
def change_donation_status(donation_id: int):
    payload = request.get_json(silent=True) or {}
    donation, err = update_donation_status(
        donation_id=donation_id,
        new_status=(payload.get("status") or "").strip(),
        actor=g.current_user,
        pickup_code=(payload.get("pickup_code") or "").strip(),
        beneficiaries_served=payload.get("beneficiaries_served"),
        distribution_note=(payload.get("distribution_note") or "").strip(),
    )
    if err:
        return json_response(False, err, None, 400)
    return json_response(True, f"Status updated to {donation.status}.", donation.to_dict(include_contact=True))


# ---------------- REQUESTS, PICKUPS & DISTRIBUTIONS ----------------

@api.route("/donations/<int:donation_id>/requests", methods=["POST"])
@auth_required("ngo", "admin")
def submit_request(donation_id: int):
    payload = request.get_json(silent=True) or {}
    req, err = request_donation(donation_id, g.current_user, payload)
    if err:
        return json_response(False, err, None, 400)
    return json_response(True, "Request submitted.", req.to_dict(), 201)


@api.route("/requests/my", methods=["GET"])
@auth_required()
def my_requests():
    user = g.current_user
    if user.role == "ngo":
        reqs = DonationRequest.query.filter_by(receiver_id=user.id).order_by(DonationRequest.created_at.desc()).all()
        return json_response(True, "NGO requests loaded.", [r.to_dict(include_pickup_details=True) for r in reqs])
    if user.role == "donor":
        reqs = (
            DonationRequest.query.join(Donation)
            .filter(Donation.donor_id == user.id)
            .order_by(DonationRequest.created_at.desc())
            .all()
        )
        return json_response(True, "Donor incoming requests loaded.", [r.to_dict(include_pickup_details=True) for r in reqs])
    reqs = DonationRequest.query.order_by(DonationRequest.created_at.desc()).all()
    return json_response(True, "All requests loaded.", [r.to_dict(include_pickup_details=True) for r in reqs])


@api.route("/requests/<int:request_id>", methods=["PATCH"])
@auth_required()
def update_request(request_id: int):
    payload = request.get_json(silent=True) or {}
    action = (payload.get("action") or "").strip().lower()
    req, err = decide_request(request_id, action, g.current_user)
    if err:
        return json_response(False, err, None, 400)
    return json_response(True, f"Request {action}ed.", req.to_dict(include_pickup_details=True))


@api.route("/pickups", methods=["GET"])
@auth_required()
def list_pickups():
    user = g.current_user
    if user.role == "donor":
        rows = (
            PickupAssignment.query.join(Donation)
            .filter(Donation.donor_id == user.id)
            .order_by(PickupAssignment.scheduled_at.desc())
            .all()
        )
    elif user.role == "ngo":
        rows = (
            PickupAssignment.query.join(DonationRequest)
            .filter(DonationRequest.receiver_id == user.id)
            .order_by(PickupAssignment.scheduled_at.desc())
            .all()
        )
    else:
        rows = PickupAssignment.query.order_by(PickupAssignment.scheduled_at.desc()).all()
    return json_response(True, "Pickups loaded.", [p.to_dict() for p in rows])


@api.route("/pickups/<int:assignment_id>/claim", methods=["POST"])
@auth_required("volunteer", "admin")
def claim_pickup(assignment_id: int):
    assignment, err = claim_pickup_assignment(assignment_id, g.current_user)
    if err:
        return json_response(False, err, None, 400)
    return json_response(True, "Pickup assignment claimed.", assignment.to_dict())


@api.route("/distributions", methods=["GET"])
@auth_required()
def list_distributions():
    user = g.current_user
    q = DistributionRecord.query.order_by(DistributionRecord.distributed_at.desc())
    if user.role == "ngo":
        q = q.filter_by(ngo_user_id=user.id)
    return json_response(True, "Distributions loaded.", [d.to_dict() for d in q.all()])


@api.route("/beneficiaries", methods=["GET", "POST"])
@auth_required("ngo", "admin")
def manage_beneficiaries():
    if request.method == "GET":
        q = Beneficiary.query.order_by(Beneficiary.created_at.desc())
        if g.current_user.role == "ngo":
            q = q.filter_by(ngo_user_id=g.current_user.id)
        return json_response(True, "Beneficiaries loaded.", [b.to_dict() for b in q.all()])

    payload = request.get_json(silent=True) or {}
    group_name = (payload.get("group_name") or "").strip()
    location = (payload.get("location") or "").strip()
    if not group_name or not location:
        return json_response(False, "Group name and location are required.", None, 400)
    b = Beneficiary(
        ngo_user_id=g.current_user.id,
        group_name=group_name,
        location=location,
        people_count=max(1, int(payload.get("people_count") or 10)),
        dietary_notes=(payload.get("dietary_notes") or "General").strip(),
    )
    db.session.add(b)
    db.session.commit()
    return json_response(True, "Beneficiary group added.", b.to_dict(), 201)


@api.route("/reviews", methods=["GET", "POST"])
@auth_required()
def manage_reviews():
    if request.method == "GET":
        rows = Review.query.order_by(Review.created_at.desc()).limit(30).all()
        return json_response(True, "Reviews loaded.", [r.to_dict() for r in rows])

    payload = request.get_json(silent=True) or {}
    donation_id = int(payload.get("donation_id") or 0)
    to_user_id = int(payload.get("to_user_id") or 0)
    rating = int(payload.get("rating") or 5)
    if not donation_id or not to_user_id or not (1 <= rating <= 5):
        return json_response(False, "Valid donation_id, to_user_id, and rating (1-5) required.", None, 400)
    r = Review(
        donation_id=donation_id,
        from_user_id=g.current_user.id,
        to_user_id=to_user_id,
        rating=rating,
        comment=(payload.get("comment") or "").strip(),
    )
    db.session.add(r)
    db.session.commit()
    return json_response(True, "Review submitted.", r.to_dict(), 201)


@api.route("/complaints", methods=["GET", "POST"])
@auth_required()
def manage_complaints():
    if request.method == "GET":
        q = Complaint.query.order_by(Complaint.created_at.desc())
        if g.current_user.role != "admin":
            q = q.filter_by(reporter_id=g.current_user.id)
        return json_response(True, "Complaints loaded.", [c.to_dict() for c in q.all()])

    payload = request.get_json(silent=True) or {}
    reason = (payload.get("reason") or "").strip()
    if len(reason) < 5:
        return json_response(False, "Please provide a descriptive complaint reason.", None, 400)
    c = Complaint(
        reporter_id=g.current_user.id,
        target_type=(payload.get("target_type") or "donation").strip(),
        target_id=int(payload.get("target_id") or 0),
        reason=reason,
    )
    db.session.add(c)
    db.session.commit()
    return json_response(True, "Complaint submitted for admin review.", c.to_dict(), 201)


@api.route("/admin/complaints/<int:complaint_id>", methods=["PATCH"])
@auth_required("admin")
def resolve_complaint(complaint_id: int):
    c = db.session.get(Complaint, complaint_id)
    if not c:
        return json_response(False, "Complaint not found.", None, 404)
    payload = request.get_json(silent=True) or {}
    c.status = (payload.get("status") or "Resolved").strip()
    c.resolution_note = (payload.get("resolution_note") or "").strip()
    log_audit(g.current_user.id, "complaint_updated", "complaint", c.id, "", c.status, c.resolution_note)
    db.session.commit()
    return json_response(True, "Complaint updated.", c.to_dict())


# ---------------- AI, RAG, MATCHING AGENT, OPENCLAW, AI USAGE LOG ----------------

@api.route("/matches/<int:donation_id>", methods=["GET"])
def smart_matches(donation_id: int):
    donation = db.session.get(Donation, donation_id)
    if not donation:
        return json_response(False, "Donation not found.", None, 404)
    max_km_arg = request.args.get("max_km")
    max_km = float(max_km_arg) if max_km_arg else None
    orgs = Organization.query.filter_by(verification_status="verified").all()
    ranked = recommend_ngos_for_donation(donation, orgs, verified_only=True, max_distance_km=max_km)
    return json_response(
        True,
        "AI Matching Agent recommendations generated.",
        {"donation_id": donation.id, "donation_title": donation.title, "matches": ranked},
    )


@api.route("/ai/suggest-category", methods=["POST"])
def ai_suggest_category():
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    if not title:
        return json_response(False, "Food title is required.", None, 400)
    user = current_authenticated_user()
    suggestion = suggest_donation_ai_metadata(
        title=title,
        description=payload.get("description") or "",
        storage_note=payload.get("storage_note") or "",
        user_id=user.id if user else None,
    )
    return json_response(True, "AI metadata suggested.", suggestion)


@api.route("/ai/rag-query", methods=["POST"])
def ai_rag_query():
    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()
    if not question:
        return json_response(False, "Question is required.", None, 400)
    user = current_authenticated_user()
    res = query_rag(
        question=question,
        top_k=int(payload.get("top_k") or 3),
        category_filter=payload.get("category_filter"),
        doc_type_filter=payload.get("doc_type_filter"),
        user_id=user.id if user else None,
    )
    return json_response(True, "RAG answer generated.", res)


@api.route("/ai/openclaw", methods=["POST"])
def ai_openclaw():
    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()
    if not question:
        return json_response(False, "Prompt is required.", None, 400)
    user = current_authenticated_user()
    res = run_openclaw_assistant(question, user=user)
    return json_response(True, "OpenClaw orchestration completed.", res)


@api.route("/ai/usage-logs", methods=["GET", "POST"])
def ai_usage_logs():
    if request.method == "GET":
        tool = (request.args.get("tool") or "").strip()
        q_str = (request.args.get("q") or "").strip().lower()
        date_from = (request.args.get("date_from") or "").strip()
        date_to = (request.args.get("date_to") or "").strip()
        fmt = (request.args.get("format") or "json").strip().lower()

        query = AIUsageLog.query.order_by(AIUsageLog.timestamp.desc())
        if tool:
            query = query.filter(AIUsageLog.tool_name.ilike(f"%{tool}%"))
        if date_from:
            try:
                query = query.filter(AIUsageLog.timestamp >= datetime.fromisoformat(date_from))
            except ValueError:
                pass
        if date_to:
            try:
                query = query.filter(AIUsageLog.timestamp <= datetime.fromisoformat(date_to + "T23:59:59"))
            except ValueError:
                pass

        rows = [
            r
            for r in query.all()
            if not q_str
            or q_str in f"{r.tool_name} {r.task_performed} {r.prompt_used} {r.where_used}".lower()
        ]

        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow([
                "ID", "Tool", "Timestamp", "Task", "Prompt", "Output", "Files",
                "Developer Changes", "Validation", "Where Used", "Decision Reason", "Test Results",
            ])
            for r in rows:
                writer.writerow([
                    r.id, r.tool_name, r.timestamp.isoformat(), r.task_performed, r.prompt_used,
                    r.ai_output, r.files_affected, r.developer_changes, r.validation_performed,
                    r.where_used, r.decision_reason, r.test_results,
                ])
            return Response(
                buf.getvalue(),
                mimetype="text/csv",
                headers={"Content-Disposition": "attachment; filename=ai_usage_logs.csv"},
            )

        return json_response(True, "AI usage logs loaded.", [r.to_dict() for r in rows])

    user = current_authenticated_user()
    if not user or user.role != "admin":
        return json_response(False, "Admin authentication required to log AI usage.", None, 403)
    payload = request.get_json(silent=True) or {}
    if not payload.get("tool_name") or not payload.get("task_performed"):
        return json_response(False, "tool_name and task_performed are required.", None, 400)
    entry = AIUsageLog(
        tool_name=payload["tool_name"].strip(),
        task_performed=payload["task_performed"].strip(),
        prompt_used=(payload.get("prompt_used") or "").strip(),
        ai_output=(payload.get("ai_output") or "").strip(),
        files_affected=(payload.get("files_affected") or "").strip(),
        developer_changes=(payload.get("developer_changes") or "").strip(),
        validation_performed=(payload.get("validation_performed") or "").strip(),
        where_used=(payload.get("where_used") or "").strip(),
        decision_reason=(payload.get("decision_reason") or "").strip(),
        test_results=(payload.get("test_results") or "Passed").strip(),
        developer_notes=(payload.get("developer_notes") or "").strip(),
    )
    db.session.add(entry)
    db.session.commit()
    return json_response(True, "AI usage log recorded.", entry.to_dict(), 201)


@api.route("/ai/interactions", methods=["GET"])
@auth_required("admin")
def list_ai_interactions():
    rows = AIInteractionHistory.query.order_by(AIInteractionHistory.created_at.desc()).limit(30).all()
    return json_response(True, "AI interaction history loaded.", [r.to_dict() for r in rows])


# ---------------- ADMIN, NGOS, NOTIFICATIONS & N8N WEBHOOKS ----------------

@api.route("/ngos", methods=["GET"])
def list_ngos():
    user = current_authenticated_user()
    is_admin = bool(user and user.role == "admin")
    orgs = Organization.query.order_by(Organization.created_at.desc()).all()
    result = []
    for o in orgs:
        d = o.to_dict(include_private=is_admin)
        if o.user and o.user.ngo_profile:
            d["food_needs"] = o.user.ngo_profile.food_needs
            d["capacity_servings"] = o.user.ngo_profile.capacity_servings
        result.append(d)
    return json_response(True, "NGOs loaded.", result)


@api.route("/admin/ngos/<int:org_id>/verify", methods=["PATCH"])
@auth_required("admin")
def verify_ngo(org_id: int):
    org = db.session.get(Organization, org_id)
    if not org:
        return json_response(False, "Organization not found.", None, 404)
    payload = request.get_json(silent=True) or {}
    status = (payload.get("verification_status") or "verified").strip().lower()
    note = (payload.get("note") or "").strip()
    if status not in ("verified", "rejected", "pending"):
        return json_response(False, "Invalid verification status.", None, 400)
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
    return json_response(True, f"NGO marked {status}.", org.to_dict(include_private=True))


@api.route("/admin/donors/<int:donor_profile_id>/verify", methods=["PATCH"])
@auth_required("admin")
def verify_donor_profile(donor_profile_id: int):
    dp = db.session.get(DonorProfile, donor_profile_id)
    if not dp:
        return json_response(False, "Donor profile not found.", None, 404)
    payload = request.get_json(silent=True) or {}
    status = (payload.get("verification_status") or "verified").strip().lower()
    note = (payload.get("note") or "").strip()
    if status not in ("verified", "rejected", "pending"):
        return json_response(False, "Invalid status.", None, 400)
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
    return json_response(True, f"Donor profile marked {status}.", dp.to_dict(include_private=True))


@api.route("/admin/users", methods=["GET"])
@auth_required("admin")
def admin_list_users():
    users = User.query.order_by(User.created_at.desc()).all()
    return json_response(True, "Users loaded.", [u.to_dict(include_private=True) for u in users])


@api.route("/admin/users/<int:user_id>/suspend", methods=["PATCH"])
@auth_required("admin")
def admin_toggle_suspend(user_id: int):
    u = db.session.get(User, user_id)
    if not u:
        return json_response(False, "User not found.", None, 404)
    if u.id == g.current_user.id:
        return json_response(False, "Cannot suspend your own admin account.", None, 400)
    payload = request.get_json(silent=True) or {}
    u.is_suspended = bool(payload.get("is_suspended", not u.is_suspended))
    log_audit(g.current_user.id, "user_suspension", "user", u.id, "", "suspended" if u.is_suspended else "active", u.email)
    db.session.commit()
    return json_response(True, "User suspension status updated.", u.to_dict(include_private=True))


@api.route("/admin/audit-logs", methods=["GET"])
@auth_required("admin")
def admin_audit_logs():
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(50).all()
    return json_response(True, "Audit logs loaded.", [a.to_dict() for a in logs])


@api.route("/admin/summary", methods=["GET"])
def admin_summary():
    total_servings = db.session.query(db.func.coalesce(db.func.sum(Donation.servings), 0)).scalar()
    completed_servings = (
        db.session.query(db.func.coalesce(db.func.sum(Donation.servings), 0))
        .filter(Donation.status == "Completed")
        .scalar()
    )
    categories: Dict[str, int] = {}
    for d in Donation.query.all():
        categories[d.category] = categories.get(d.category, 0) + 1

    return json_response(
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
            "open_complaints": Complaint.query.filter_by(status="Open").count(),
            "total_servings": int(total_servings or 0),
            "completed_servings": int(completed_servings or 0),
            "pickups": PickupAssignment.query.count(),
            "distributions": DistributionRecord.query.count(),
            "workflow_events": WorkflowEvent.query.count(),
            "category_breakdown": categories,
        },
    )


@api.route("/notifications", methods=["GET"])
@auth_required()
def get_notifications():
    notes = (
        Notification.query.filter_by(user_id=g.current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(25)
        .all()
    )
    return json_response(True, "Notifications loaded.", [n.to_dict() for n in notes])


@api.route("/notifications/read", methods=["POST"])
@auth_required()
def mark_notifications_read():
    Notification.query.filter_by(user_id=g.current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return json_response(True, "Notifications marked as read.")


@api.route("/automation/events", methods=["GET"])
def automation_events():
    events = WorkflowEvent.query.order_by(WorkflowEvent.created_at.desc()).limit(25).all()
    return json_response(True, "Workflow events loaded.", [e.to_dict() for e in events])


@api.route("/automation/run-expiry-check", methods=["POST"])
@auth_required("admin")
def trigger_expiry_check():
    result = process_n8n_inbound_action("expire_overdue_donations", {"source": "admin-dashboard"})
    return json_response(True, "Expiry check executed.", result)


@api.route("/webhooks/n8n", methods=["POST"])
def n8n_inbound_webhook():
    expected = current_app.config.get("N8N_WEBHOOK_SECRET", "foodbridge-n8n-secret")
    provided = request.headers.get("X-FoodBridge-Secret", "")
    if expected and provided != expected:
        return json_response(False, "Invalid n8n webhook secret.", None, 403)
    payload = request.get_json(silent=True) or {}
    action = (payload.get("action") or "expire_overdue_donations").strip()
    result = process_n8n_inbound_action(action, payload.get("data") or {})
    return json_response(True, "n8n webhook processed.", result)
