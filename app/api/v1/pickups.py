from flask import Blueprint, g

from app.models import Donation, DonationRequest, PickupAssignment
from app.services.donation_service import claim_pickup_assignment
from app.utils.responses import error_response, ok_response
from app.utils.security import auth_required

pickups_bp = Blueprint("api_v1_pickups", __name__, url_prefix="/pickups")


@pickups_bp.route("", methods=["GET"])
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
    return ok_response([p.to_dict() for p in rows])


@pickups_bp.route("/<int:assignment_id>/claim", methods=["POST"])
@auth_required("volunteer", "admin")
def claim_pickup(assignment_id: int):
    assignment, err = claim_pickup_assignment(assignment_id, g.current_user)
    if err:
        return error_response("CLAIM_FAILED", err, 400)
    return ok_response(assignment.to_dict())
