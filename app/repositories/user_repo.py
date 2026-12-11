from typing import Optional
from app import db
from app.models import User


class UserRepository:
    @staticmethod
    def get_by_id(user_id: int) -> Optional[User]:
        return db.session.get(User, user_id)

    @staticmethod
    def get_by_email(email: str) -> Optional[User]:
        return User.query.filter_by(email=(email or "").strip().lower()).first()

    @staticmethod
    def list_paginated(page: int = 1, per_page: int = 20):
        per_page = min(max(per_page, 1), 50)
        page = max(page, 1)
        return User.query.order_by(User.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
