import os
import re
import time
from collections import defaultdict
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, Tuple

from flask import current_app, g, jsonify, request, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.utils import secure_filename

from app import db
from app.models import User

_LOGIN_ATTEMPTS: Dict[str, List[float]] = defaultdict(list)
RATE_LIMIT_WINDOW_SEC = 300
RATE_LIMIT_MAX_ATTEMPTS = 15


def validate_password_strength(password: str) -> Optional[str]:
    if not password or len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain both letters and numbers."
    return None


def check_login_rate_limit(identifier: str) -> bool:
    """Return True if request is allowed, False if rate limit exceeded."""
    if current_app.config.get("TESTING", False):
        return True
    now = time.time()
    recent = [ts for ts in _LOGIN_ATTEMPTS[identifier] if now - ts < RATE_LIMIT_WINDOW_SEC]
    _LOGIN_ATTEMPTS[identifier] = recent
    if len(recent) >= RATE_LIMIT_MAX_ATTEMPTS:
        return False
    _LOGIN_ATTEMPTS[identifier].append(now)
    return True


def reset_login_rate_limit(identifier: str) -> None:
    _LOGIN_ATTEMPTS.pop(identifier, None)


def _token_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="foodbridge-auth-v1")


def generate_auth_token(user: User) -> str:
    return _token_serializer().dumps({"user_id": user.id, "role": user.role})


def current_authenticated_user() -> Optional[User]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        try:
            payload = _token_serializer().loads(token, max_age=86400 * 7)
            user = db.session.get(User, payload.get("user_id"))
            if user and user.is_active and not user.is_suspended:
                return user
        except (BadSignature, SignatureExpired):
            return None

    uid = session.get("user_id")
    if uid:
        user = db.session.get(User, uid)
        if user and user.is_active and not user.is_suspended:
            return user
    return None


def json_response(
    success: bool, message: str, data: Any = None, status: int = 200
) -> Tuple[Any, int]:
    return jsonify({"success": success, "message": message, "data": data}), status


def auth_required(*roles: str) -> Callable:
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            user = current_authenticated_user()
            if not user:
                return json_response(False, "Authentication required.", None, 401)
            if roles and user.role not in roles:
                return json_response(
                    False, f"Access denied for role '{user.role}'.", None, 403
                )
            g.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def validate_and_save_image(file_storage: Any) -> Tuple[Optional[str], Optional[str]]:
    if not file_storage or not getattr(file_storage, "filename", ""):
        return None, "No image file provided."

    filename = secure_filename(file_storage.filename)
    if "." not in filename:
        return None, "Invalid file name."
    ext = filename.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})
    if ext not in allowed:
        return None, f"Unsupported image format '.{ext}'. Allowed: {', '.join(sorted(allowed))}."

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    unique_name = f"{int(time.time() * 1000)}_{filename}"
    dest = os.path.join(upload_dir, unique_name)
    file_storage.save(dest)
    return f"/uploads/{unique_name}", None
