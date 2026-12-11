import hashlib
import io
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta
from functools import wraps
from typing import Any, Callable, Optional, Tuple

import jwt
from flask import current_app, g, jsonify, request
from PIL import Image, UnidentifiedImageError

from app import db
from app.models import RefreshToken, User

COMMON_PASSWORDS = {
    "password123",
    "password1234",
    "1234567890",
    "qwerty1234",
    "admin12345",
    "welcome123",
    "letmein123",
    "foodbridge1",
    "foodbridge123",
}

MAGIC_SIGNATURES = {
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpeg": (b"\xff\xd8\xff",),
    "webp": (b"RIFF",),
}


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def validate_password_strength(password: str, email: str = "") -> Optional[str]:
    if not password or len(password) < 10:
        return "Password must be at least 10 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain at least one letter and one digit."
    lowered = password.lower()
    if lowered in COMMON_PASSWORDS:
        return "Password is too common. Please choose a stronger password."
    if email:
        clean_email = email.strip().lower()
        local_part = clean_email.split("@", 1)[0]
        if clean_email in lowered or (len(local_part) >= 3 and local_part in lowered):
            return "Password must not contain your email address."
    return None


def generate_access_token(user: User) -> str:
    now = datetime.utcnow()
    exp_minutes = int(current_app.config.get("JWT_ACCESS_EXPIRES_MINUTES", 15))
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "iat": now,
        "exp": now + timedelta(minutes=exp_minutes),
        "type": "access",
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def issue_refresh_token(user: User, family_id: Optional[str] = None) -> str:
    raw_token = secrets.token_urlsafe(48)
    days = int(current_app.config.get("JWT_REFRESH_EXPIRES_DAYS", 7))
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        family_id=family_id or uuid.uuid4().hex,
        expires_at=datetime.utcnow() + timedelta(days=days),
    )
    db.session.add(rt)
    db.session.commit()
    return raw_token


def revoke_all_user_refresh_tokens(user_id: int) -> None:
    now = datetime.utcnow()
    RefreshToken.query.filter(
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": now})
    db.session.commit()


def rotate_refresh_token(raw_token: str) -> Tuple[Optional[User], Optional[str], Optional[str]]:
    if not raw_token:
        return None, None, "Refresh token missing."
    token_hash = hash_token(raw_token)
    record = RefreshToken.query.filter_by(token_hash=token_hash).first()
    if not record:
        return None, None, "Invalid refresh token."
    if record.revoked_at is not None:
        # Token reuse detected: revoke entire family
        RefreshToken.query.filter_by(family_id=record.family_id).update(
            {"revoked_at": datetime.utcnow()}
        )
        db.session.commit()
        return None, None, "Refresh token has been revoked."
    if record.expires_at < datetime.utcnow():
        return None, None, "Refresh token expired."

    user = db.session.get(User, record.user_id)
    if not user or not user.is_active or user.is_suspended:
        return None, None, "Account unavailable."

    record.revoked_at = datetime.utcnow()
    new_raw = issue_refresh_token(user, family_id=record.family_id)
    return user, new_raw, None


def verify_csrf_for_cookie_auth() -> Optional[str]:
    cookie_csrf = request.cookies.get("fb_csrf", "")
    header_csrf = request.headers.get("X-CSRF-Token", "")
    if not cookie_csrf or not header_csrf or not secrets.compare_digest(cookie_csrf, header_csrf):
        return "CSRF token missing or invalid."
    return None


def set_auth_cookies(response: Any, refresh_token: str) -> str:
    csrf_token = secrets.token_urlsafe(24)
    max_age = int(current_app.config.get("JWT_REFRESH_EXPIRES_DAYS", 7)) * 86400
    secure = bool(current_app.config.get("SESSION_COOKIE_SECURE", False))
    response.set_cookie(
        "fb_refresh",
        refresh_token,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite="Strict",
        path="/api/v1/auth",
    )
    response.set_cookie(
        "fb_csrf",
        csrf_token,
        max_age=max_age,
        httponly=False,
        secure=secure,
        samesite="Strict",
        path="/",
    )
    return csrf_token


def clear_auth_cookies(response: Any) -> None:
    response.delete_cookie("fb_refresh", path="/api/v1/auth")
    response.delete_cookie("fb_csrf", path="/")


def current_authenticated_user() -> Optional[User]:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
        if payload.get("type") != "access":
            return None
        user = db.session.get(User, int(payload["sub"]))
        if user and user.is_active and not user.is_suspended:
            return user
    except (jwt.PyJWTError, ValueError, KeyError):
        return None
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

    raw_bytes = file_storage.read()
    max_bytes = int(current_app.config.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024))
    if not raw_bytes or len(raw_bytes) > max_bytes:
        return None, "Image is empty or exceeds 5 MB limit."

    # Verify magic bytes
    is_magic_valid = (
        raw_bytes.startswith(MAGIC_SIGNATURES["png"][0])
        or raw_bytes.startswith(MAGIC_SIGNATURES["jpeg"][0])
        or (raw_bytes.startswith(MAGIC_SIGNATURES["webp"][0]) and b"WEBP" in raw_bytes[:16])
    )
    if not is_magic_valid:
        return None, "Invalid image magic bytes. Only PNG, JPEG, and WEBP are allowed."

    # Decode & re-encode via Pillow to strip EXIF/metadata or embedded payloads
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img2:
            fmt = (img2.format or "PNG").upper()
            if fmt not in ("PNG", "JPEG", "WEBP"):
                return None, f"Unsupported image format '{fmt}'."
            ext = "jpg" if fmt == "JPEG" else fmt.lower()
            upload_dir = current_app.config["UPLOAD_FOLDER"]
            os.makedirs(upload_dir, exist_ok=True)
            random_name = f"{uuid.uuid4().hex}.{ext}"
            dest = os.path.join(upload_dir, random_name)
            clean_img = img2.convert("RGB") if fmt == "JPEG" else img2
            clean_img.save(dest, format=fmt)
            return f"/uploads/{random_name}", None
    except (UnidentifiedImageError, OSError, ValueError):
        return None, "Corrupted or invalid image file."
