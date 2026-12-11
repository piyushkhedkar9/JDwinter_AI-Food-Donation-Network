import math
from flask import Blueprint, g, request
from marshmallow import ValidationError

from app import db
from app.models import Organization
from app.repositories.donation_repo import DonationRepository
from app.schemas.donation_schema import DonationCreateSchema, DonationUpdateSchema
from app.services.donation_service import create_donation, delete_donation, update_donation
from app.services.matching_agent import haversine_km, recommend_ngos_for_donation
from app.utils.responses import error_response, ok_response
from app.utils.security import auth_required, current_authenticated_user, validate_and_save_image
from app.utils.validators import validate_coordinates

donations_bp = Blueprint("api_v1_donations", __name__, url_prefix="/donations")


def _can_see_contact(user, donation) -> bool:
    if not user:
        return False
    if user.role == "admin" or user.id == donation.donor_id:
        return True
    if donation.assignment and donation.assignment.volunteer_id == user.id:
        return True
    return DonationRepository.get_accepted_request(donation.id, user.id) is not None


@donations_bp.route("", methods=["GET"])
def list_donations():
    user = current_authenticated_user()
    category = (request.args.get("category") or "").strip()
    status = (request.args.get("status") or "").strip()
    search = (request.args.get("q") or "").strip().lower()
    mine_only = request.args.get("mine") == "1"
    sort_by = (request.args.get("sort") or "recent").strip().lower()
    page = max(int(request.args.get("page", 1) or 1), 1)
    per_page = min(max(int(request.args.get("per_page", 20) or 20), 1), 50)

    user_lat, user_lng, coord_err = validate_coordinates(request.args.get("lat"), request.args.get("lng"))
    if coord_err:
        return error_response("INVALID_COORDS", coord_err, 400)
    radius_arg = request.args.get("radius_km") or request.args.get("max_km")
    radius_km = float(radius_arg) if radius_arg else None

    rows = DonationRepository.query_filtered(
        donor_id=user.id if (mine_only and user) else None,
        category=category,
        status=status,
        lat=user_lat,
        lng=user_lng,
        radius_km=radius_km,
    )

    items = []
    for d in rows:
        if d.is_expired():
            d.status = "Expired"
            db.session.commit()
        if search and search not in f"{d.title} {d.description} {d.city} {d.category}".lower():
            continue
        dist = haversine_km(user_lat, user_lng, d.latitude, d.longitude)
        if radius_km is not None and dist is not None and dist > radius_km:
            continue
        row = d.to_dict(include_contact=_can_see_contact(user, d))
        row["distance_km"] = dist
        items.append(row)

    if sort_by == "distance" and user_lat is not None:
        items.sort(key=lambda x: x["distance_km"] if x["distance_km"] is not None else 1e9)

    total = len(items)
    start = (page - 1) * per_page
    paged = items[start : start + per_page]
    return ok_response(
        paged,
        200,
        meta={"page": page, "per_page": per_page, "total": total, "pages": max(math.ceil(total / per_page), 1)},
    )


@donations_bp.route("", methods=["POST"])
@auth_required("donor", "admin")
def publish_donation():
    try:
        data = DonationCreateSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Invalid donation payload.", 400, err.messages)
    donation, err = create_donation(g.current_user, data)
    if err:
        code = "UNVERIFIED_DONOR" if "verified by an admin" in err else "VALIDATION_ERROR"
        return error_response(code, err, 403 if code == "UNVERIFIED_DONOR" else 400)
    return ok_response(donation.to_dict(include_contact=True), 201)


@donations_bp.route("/uploads/image", methods=["POST"])
@auth_required("donor", "admin")
def upload_image():
    url, err = validate_and_save_image(request.files.get("image"))
    if err:
        return error_response("INVALID_UPLOAD", err, 400)
    return ok_response({"image_url": url}, 201)


@donations_bp.route("/<int:donation_id>", methods=["GET"])
def get_donation(donation_id: int):
    donation = DonationRepository.get_by_id(donation_id)
    if not donation:
        return error_response("NOT_FOUND", "Donation not found.", 404)
    user = current_authenticated_user()
    data = donation.to_dict(include_contact=_can_see_contact(user, donation))
    if user and (user.id == donation.donor_id or user.role == "admin"):
        data["requests"] = [r.to_dict() for r in donation.requests]
    return ok_response(data)


@donations_bp.route("/<int:donation_id>", methods=["PATCH"])
@auth_required("donor", "admin")
def edit_donation(donation_id: int):
    try:
        data = DonationUpdateSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Invalid update payload.", 400, err.messages)
    donation, err = update_donation(donation_id, g.current_user, data)
    if err:
        return error_response("UPDATE_FAILED", err, 400)
    return ok_response(donation.to_dict(include_contact=True))


@donations_bp.route("/<int:donation_id>", methods=["DELETE"])
@auth_required("donor", "admin")
def remove_donation(donation_id: int):
    ok, err = delete_donation(donation_id, g.current_user)
    if not ok:
        return error_response("DELETE_FAILED", err or "Delete failed.", 400)
    return ok_response({"deleted": True})


@donations_bp.route("/<int:donation_id>/matches", methods=["GET"])
def matching_scores(donation_id: int):
    donation = DonationRepository.get_by_id(donation_id)
    if not donation:
        return error_response("NOT_FOUND", "Donation not found.", 404)
    max_km_arg = request.args.get("max_km")
    max_km = float(max_km_arg) if max_km_arg else None
    orgs = Organization.query.filter_by(verification_status="verified").all()
    ranked = recommend_ngos_for_donation(donation, orgs, verified_only=True, max_distance_km=max_km)
    return ok_response({"donation_id": donation.id, "donation_title": donation.title, "matches": ranked})
