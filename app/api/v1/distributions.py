from flask import Blueprint, g

from app.models import DistributionRecord
from app.utils.responses import ok_response
from app.utils.security import auth_required

distributions_bp = Blueprint("api_v1_distributions", __name__, url_prefix="/distributions")


@distributions_bp.route("", methods=["GET"])
@auth_required()
def list_distributions():
    q = DistributionRecord.query.order_by(DistributionRecord.distributed_at.desc())
    if g.current_user.role == "ngo":
        q = q.filter_by(ngo_user_id=g.current_user.id)
    return ok_response([d.to_dict() for d in q.all()])
