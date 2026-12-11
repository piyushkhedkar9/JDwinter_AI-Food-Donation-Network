from flask import Blueprint, g, request

from app import db
from app.models import Beneficiary, Organization
from app.utils.responses import error_response, ok_response
from app.utils.security import auth_required, current_authenticated_user

ngos_bp = Blueprint("api_v1_ngos", __name__)


@ngos_bp.route("/ngos", methods=["GET"])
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
    return ok_response(result)


@ngos_bp.route("/beneficiaries", methods=["GET", "POST"])
@auth_required("ngo", "admin")
def manage_beneficiaries():
    if request.method == "GET":
        q = Beneficiary.query.order_by(Beneficiary.created_at.desc())
        if g.current_user.role == "ngo":
            q = q.filter_by(ngo_user_id=g.current_user.id)
        return ok_response([b.to_dict() for b in q.all()])

    payload = request.get_json(silent=True) or {}
    group_name = (payload.get("group_name") or "").strip()
    location = (payload.get("location") or "").strip()
    if not group_name or not location:
        return error_response("VALIDATION_ERROR", "Group name and location are required.", 400)
    b = Beneficiary(
        ngo_user_id=g.current_user.id,
        group_name=group_name,
        location=location,
        people_count=max(1, int(payload.get("people_count") or 10)),
        dietary_notes=(payload.get("dietary_notes") or "General").strip(),
    )
    db.session.add(b)
    db.session.commit()
    return ok_response(b.to_dict(), 201)
