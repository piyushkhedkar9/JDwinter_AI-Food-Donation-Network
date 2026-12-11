import secrets
from datetime import datetime, timedelta
from flask import Blueprint, g, make_response, request
from marshmallow import ValidationError

from app import db, limiter
from app.models import DonorProfile, EmailToken, NGOProfile, Organization, RefreshToken, User, VolunteerProfile
from app.repositories.user_repo import UserRepository
from app.schemas.auth_schema import EmailResetSchema, LoginSchema, PasswordChangeSchema, RegisterSchema
from app.services.donation_service import log_audit
from app.services.email_service import send_password_reset_email, send_verification_email
from app.utils.responses import error_response, ok_response
from app.utils.security import (
    auth_required,
    clear_auth_cookies,
    current_authenticated_user,
    generate_access_token,
    hash_token,
    issue_refresh_token,
    revoke_all_user_refresh_tokens,
    rotate_refresh_token,
    set_auth_cookies,
    validate_password_strength,
    verify_csrf_for_cookie_auth,
)

auth_bp = Blueprint("api_v1_auth", __name__, url_prefix="/auth")


@auth_bp.route("/register", methods=["POST"])
@limiter.limit("10 per minute")
def register():
    try:
        data = RegisterSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Invalid registration fields.", 400, err.messages)

    email = data["email"].strip().lower()
    pw_err = validate_password_strength(data["password"], email)
    if pw_err:
        return error_response("WEAK_PASSWORD", pw_err, 400, {"password": [pw_err]})

    if UserRepository.get_by_email(email):
        return error_response("EMAIL_EXISTS", "An account with this email already exists.", 409)

    user = User(
        full_name=data["full_name"].strip(),
        email=email,
        phone=data["phone"].strip(),
        role=data["role"],
        email_verified=False,
    )
    user.set_password(data["password"])
    db.session.add(user)
    db.session.flush()

    if data["role"] == "donor":
        db.session.add(
            DonorProfile(
                user_id=user.id,
                donor_type=data["donor_type"],
                business_name=data["business_name"] or user.full_name,
                license_number=data["license_number"],
                address=data["address"],
                city=data["city"],
                latitude=data["latitude"],
                longitude=data["longitude"],
                verification_status="pending",
            )
        )
    elif data["role"] == "ngo":
        org = Organization(
            user_id=user.id,
            organization_name=data["organization_name"] or user.full_name,
            registration_no=data["registration_no"],
            address=data["address"],
            city=data["city"],
            latitude=data["latitude"],
            longitude=data["longitude"],
            verification_status="pending",
            contact_person=user.full_name,
        )
        db.session.add(org)
        db.session.flush()
        db.session.add(
            NGOProfile(
                user_id=user.id,
                organization_id=org.id,
                food_needs=data["food_needs"],
                capacity_servings=data["capacity_servings"],
            )
        )
    elif data["role"] == "volunteer":
        db.session.add(
            VolunteerProfile(
                user_id=user.id,
                vehicle_type=data["vehicle_type"],
                service_area=data["service_area"],
                city=data["city"],
                latitude=data["latitude"],
                longitude=data["longitude"],
                availability_status="Available",
            )
        )

    raw_token = secrets.token_urlsafe(32)
    db.session.add(
        EmailToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            purpose="verify_email",
            expires_at=datetime.utcnow() + timedelta(hours=24),
        )
    )
    log_audit(user.id, "user_registered", "user", user.id, "", user.role, f"Registered {email}")
    db.session.commit()
    send_verification_email(user.email, user.full_name, raw_token)
    return ok_response({"user": user.to_dict(include_private=True)}, 201)


@auth_bp.route("/verify-email", methods=["POST"])
@limiter.limit("20 per minute")
def verify_email():
    payload = request.get_json(silent=True) or {}
    raw_token = (payload.get("token") or request.args.get("token") or "").strip()
    if not raw_token:
        return error_response("MISSING_TOKEN", "Verification token is required.", 400)
    record = EmailToken.query.filter_by(token_hash=hash_token(raw_token), purpose="verify_email").first()
    if not record or record.used_at is not None or record.expires_at < datetime.utcnow():
        return error_response("INVALID_TOKEN", "Verification token is invalid or expired.", 400)
    user = UserRepository.get_by_id(record.user_id)
    if not user:
        return error_response("NOT_FOUND", "User not found.", 404)
    user.email_verified = True
    record.used_at = datetime.utcnow()
    log_audit(user.id, "email_verified", "user", user.id, "", "verified", user.email)
    db.session.commit()
    return ok_response({"verified": True})


@auth_bp.route("/resend-verification", methods=["POST"])
@limiter.limit("3 per minute")
def resend_verification():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    user = UserRepository.get_by_email(email) if email else None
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
    return ok_response({"sent": True})


@auth_bp.route("/login", methods=["POST"])
@limiter.limit("15 per minute")
def login():
    try:
        data = LoginSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Email and password are required.", 400, err.messages)

    email = data["email"].strip().lower()
    user = UserRepository.get_by_email(email)
    if not user:
        log_audit(None, "login_failed", "user", 0, "", "", f"Unknown email attempt: {email}")
        db.session.commit()
        return error_response("INVALID_CREDENTIALS", "Invalid email or password.", 401)

    if user.is_locked():
        return error_response("ACCOUNT_LOCKED", "Account temporarily locked. Try again later.", 423)

    if not user.check_password(data["password"]):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= 5:
            user.locked_until = datetime.utcnow() + timedelta(minutes=15)
            log_audit(user.id, "account_locked", "user", user.id, "", "locked", "5 consecutive failed logins")
        else:
            log_audit(user.id, "login_failed", "user", user.id, "", "", "Invalid password")
        db.session.commit()
        return error_response("INVALID_CREDENTIALS", "Invalid email or password.", 401)

    if user.is_suspended or not user.is_active:
        return error_response("ACCOUNT_SUSPENDED", "Account is suspended or inactive.", 403)
    if user.role in ("donor", "ngo", "volunteer") and not user.email_verified:
        return error_response("EMAIL_UNVERIFIED", "Please verify your email address before signing in.", 403)

    user.failed_login_attempts = 0
    user.locked_until = None
    access_token = generate_access_token(user)
    refresh_token = issue_refresh_token(user)
    log_audit(user.id, "user_login", "user", user.id, "", user.role, "Authenticated")
    db.session.commit()

    body, status = ok_response({"user": user.to_dict(include_private=True), "token": access_token}, 200)
    resp = make_response(body, status)
    set_auth_cookies(resp, refresh_token)
    return resp


@auth_bp.route("/refresh", methods=["POST"])
@limiter.limit("30 per minute")
def refresh():
    csrf_err = verify_csrf_for_cookie_auth()
    if csrf_err:
        return error_response("CSRF_ERROR", csrf_err, 403)
    user, new_refresh, err = rotate_refresh_token(request.cookies.get("fb_refresh", ""))
    if err or not user or not new_refresh:
        body, status = error_response("INVALID_REFRESH", err or "Unauthorized", 401)
        resp = make_response(body, status)
        clear_auth_cookies(resp)
        return resp
    body, status = ok_response({"token": generate_access_token(user), "user": user.to_dict(include_private=True)}, 200)
    resp = make_response(body, status)
    set_auth_cookies(resp, new_refresh)
    return resp


@auth_bp.route("/logout", methods=["POST"])
def logout():
    raw_refresh = request.cookies.get("fb_refresh", "")
    if raw_refresh:
        csrf_err = verify_csrf_for_cookie_auth()
        if csrf_err:
            return error_response("CSRF_ERROR", csrf_err, 403)
        rec = RefreshToken.query.filter_by(token_hash=hash_token(raw_refresh)).first()
        if rec and rec.revoked_at is None:
            rec.revoked_at = datetime.utcnow()
            db.session.commit()
    body, status = ok_response({"logged_out": True}, 200)
    resp = make_response(body, status)
    clear_auth_cookies(resp)
    return resp


@auth_bp.route("/forgot-password", methods=["POST"])
@limiter.limit("5 per minute")
def forgot_password():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    user = UserRepository.get_by_email(email) if email else None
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
    return ok_response({"sent": True})


@auth_bp.route("/reset-password", methods=["POST"])
@limiter.limit("10 per minute")
def reset_password():
    try:
        data = EmailResetSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Invalid reset request.", 400, err.messages)
    record = EmailToken.query.filter_by(token_hash=hash_token(data["token"]), purpose="reset_password").first()
    if not record or record.used_at is not None or record.expires_at < datetime.utcnow():
        return error_response("INVALID_TOKEN", "Reset token is invalid or expired.", 400)
    user = UserRepository.get_by_id(record.user_id)
    if not user:
        return error_response("NOT_FOUND", "User not found.", 404)
    pw_err = validate_password_strength(data["new_password"], user.email)
    if pw_err:
        return error_response("WEAK_PASSWORD", pw_err, 400, {"new_password": [pw_err]})
    user.set_password(data["new_password"])
    user.failed_login_attempts = 0
    user.locked_until = None
    record.used_at = datetime.utcnow()
    revoke_all_user_refresh_tokens(user.id)
    log_audit(user.id, "password_reset", "user", user.id, "", "", "Password reset and sessions revoked")
    db.session.commit()
    return ok_response({"reset": True})


@auth_bp.route("/me", methods=["GET"])
def me():
    user = current_authenticated_user()
    if not user:
        return error_response("UNAUTHORIZED", "Not signed in.", 401)
    return ok_response(user.to_dict(include_private=True))


@auth_bp.route("/password", methods=["PATCH"])
@auth_required()
def change_password():
    try:
        data = PasswordChangeSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Invalid password payload.", 400, err.messages)
    if not g.current_user.check_password(data["current_password"]):
        return error_response("INVALID_PASSWORD", "Current password is incorrect.", 400)
    pw_err = validate_password_strength(data["new_password"], g.current_user.email)
    if pw_err:
        return error_response("WEAK_PASSWORD", pw_err, 400, {"new_password": [pw_err]})
    g.current_user.set_password(data["new_password"])
    revoke_all_user_refresh_tokens(g.current_user.id)
    log_audit(g.current_user.id, "password_changed", "user", g.current_user.id, "", "", "Password rotated")
    db.session.commit()
    return ok_response({"updated": True})
