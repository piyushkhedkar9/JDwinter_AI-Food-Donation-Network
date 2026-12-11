from flask import Blueprint, g

from app import db
from app.models import Notification
from app.utils.responses import ok_response
from app.utils.security import auth_required

notifications_bp = Blueprint("api_v1_notifications", __name__, url_prefix="/notifications")


@notifications_bp.route("", methods=["GET"])
@auth_required()
def get_notifications():
    notes = (
        Notification.query.filter_by(user_id=g.current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(25)
        .all()
    )
    return ok_response([n.to_dict() for n in notes])


@notifications_bp.route("/read", methods=["POST"])
@auth_required()
def mark_read():
    Notification.query.filter_by(user_id=g.current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return ok_response({"marked_read": True})
