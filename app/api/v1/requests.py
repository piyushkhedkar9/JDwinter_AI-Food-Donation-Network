from flask import Blueprint, g, request
from marshmallow import ValidationError

from app.models import Donation, DonationRequest
from app.schemas.donation_schema import RequestCreateSchema, RequestDecisionSchema
from app.services.donation_service import decide_request, request_donation
from app.utils.responses import error_response, ok_response
from app.utils.security import auth_required

requests_bp = Blueprint("api_v1_requests", __name__)


@requests_bp.route("/donations/<int:donation_id>/requests", methods=["POST"])
@auth_required("ngo", "admin")
def submit_request(donation_id: int):
    try:
        data = RequestCreateSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Invalid request payload.", 400, err.messages)
    req, err = request_donation(donation_id, g.current_user, data)
    if err:
        status = 403 if "verified by an admin" in err else 400
        return error_response("REQUEST_FAILED", err, status)
    return ok_response(req.to_dict(), 201)


@requests_bp.route("/requests/my", methods=["GET"])
@auth_required()
def my_requests():
    user = g.current_user
    if user.role == "ngo":
        reqs = DonationRequest.query.filter_by(receiver_id=user.id).order_by(DonationRequest.created_at.desc()).all()
    elif user.role == "donor":
        reqs = (
            DonationRequest.query.join(Donation)
            .filter(Donation.donor_id == user.id)
            .order_by(DonationRequest.created_at.desc())
            .all()
        )
    else:
        reqs = DonationRequest.query.order_by(DonationRequest.created_at.desc()).all()
    return ok_response([r.to_dict(include_pickup_details=True) for r in reqs])


@requests_bp.route("/requests/<int:request_id>", methods=["PATCH"])
@auth_required()
def update_request(request_id: int):
    try:
        data = RequestDecisionSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Invalid request decision.", 400, err.messages)
    req, err = decide_request(request_id, data["action"], g.current_user)
    if err:
        return error_response("DECISION_FAILED", err, 400)
    return ok_response(req.to_dict(include_pickup_details=True))
