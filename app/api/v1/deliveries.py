from flask import Blueprint, g, request
from marshmallow import ValidationError

from app.schemas.donation_schema import StatusTransitionSchema
from app.services.donation_service import update_donation_status
from app.utils.responses import error_response, ok_response
from app.utils.security import auth_required

deliveries_bp = Blueprint("api_v1_deliveries", __name__)


@deliveries_bp.route("/donations/<int:donation_id>/status", methods=["PATCH"])
@auth_required()
def transition_donation_status(donation_id: int):
    try:
        data = StatusTransitionSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return error_response("VALIDATION_ERROR", "Invalid status transition payload.", 400, err.messages)
    donation, err = update_donation_status(
        donation_id=donation_id,
        new_status=data["status"].strip(),
        actor=g.current_user,
        pickup_code=data["pickup_code"].strip(),
        beneficiaries_served=data["beneficiaries_served"],
        distribution_note=data["distribution_note"].strip(),
    )
    if err:
        return error_response("TRANSITION_FAILED", err, 400)
    return ok_response(donation.to_dict(include_contact=True))
