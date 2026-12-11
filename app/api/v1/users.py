from flask import Blueprint, g, request
from marshmallow import ValidationError

from app import db
from app.repositories.user_repo import UserRepository
from app.schemas.auth_schema import ChangeEmailSchema
from app.services.donation_service import log_audit
from app.utils.responses import error_response, ok_response
from app.utils.security import auth_required
from app.utils.validators import validate_coordinates

users_bp = Blueprint("api_v1_users", __name__, url_prefix="/users")


@users_bp.route("/profile", methods=["GET", "PATCH"])
@auth_required()
def profile():
    user = g.current_user
    if request.method == "GET":
        return ok_response(user.to_dict(include_private=True))

    payload = request.get_json(silent=True) or {}
    if "full_name" in payload and (payload["full_name"] or "").strip():
        user.full_name = payload["full_name"].strip()
    if "phone" in payload:
        user.phone = (payload["phone"] or "").strip()

    lat, lng, coord_err = validate_coordinates(payload.get("latitude"), payload.get("longitude"))
    if coord_err:
        return error_response("INVALID_COORDS", coord_err, 400)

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
    return ok_response(user.to_dict(include_private=True))


@users_bp.route("/email", methods=["PATCH"])
@auth_required()
def change_email():
    try:
        data = ChangeEmailSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Valid new email and password required.", 400, err.messages)
    if not g.current_user.check_password(data["password"]):
        return error_response("INVALID_PASSWORD", "Password is incorrect.", 400)
    new_email = data["new_email"].strip().lower()
    if UserRepository.get_by_email(new_email):
        return error_response("EMAIL_EXISTS", "Email is already in use.", 409)
    old_email = g.current_user.email
    g.current_user.email = new_email
    log_audit(g.current_user.id, "email_changed", "user", g.current_user.id, old_email, new_email, "Email updated")
    db.session.commit()
    return ok_response(g.current_user.to_dict(include_private=True))
