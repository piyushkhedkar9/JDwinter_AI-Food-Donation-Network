import os
import secrets
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

KNOWN_WEAK_SECRETS = {
    "",
    "dev",
    "secret",
    "changeme",
    "foodbridge-secret",
    "foodbridge-dev-secret-change-in-prod",
    "foodbridge-n8n-secret",
    "foodbridge-docker-secret",
}


class Config:
    ENV = os.getenv("ENV", os.getenv("FLASK_ENV", "development")).lower()
    IS_PRODUCTION = ENV == "production"

    SECRET_KEY = os.getenv("SECRET_KEY") or ("" if IS_PRODUCTION else secrets.token_urlsafe(32))
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{os.path.join(BASE_DIR, 'instance', 'foodbridge.db')}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB max upload
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # JWT & Refresh Token Configuration
    JWT_ACCESS_EXPIRES_MINUTES = int(os.getenv("JWT_ACCESS_EXPIRES_MINUTES", "15"))
    JWT_REFRESH_EXPIRES_DAYS = int(os.getenv("JWT_REFRESH_EXPIRES_DAYS", "7"))

    # Cookie & Rate-Limit Security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Strict"
    SESSION_COOKIE_SECURE = IS_PRODUCTION or os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")

    # SMTP Email Settings
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    MAIL_FROM = os.getenv("MAIL_FROM", "no-reply@foodbridge.local")
    APP_BASE_URL = os.getenv("APP_BASE_URL", "http://127.0.0.1:5000")

    # n8n Automation
    N8N_WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL", "")
    N8N_WEBHOOK_SECRET = os.getenv("N8N_WEBHOOK_SECRET", "")

    # LLM & Vector DB
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")
    LLM_API_BASE = os.getenv("LLM_API_BASE", "https://api.openai.com/v1")
    LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
    VECTOR_DB_PATH = os.path.join(BASE_DIR, "instance", "vector_store.json")


def validate_production_config(config_obj: dict) -> None:
    if config_obj.get("TESTING"):
        return
    if config_obj.get("ENV") == "production":
        secret = (config_obj.get("SECRET_KEY") or "").strip()
        if len(secret) < 32 or secret in KNOWN_WEAK_SECRETS:
            raise RuntimeError(
                "Refusing to start in production: SECRET_KEY must be at least 32 characters and non-default."
            )
        n8n_secret = (config_obj.get("N8N_WEBHOOK_SECRET") or "").strip()
        if len(n8n_secret) < 16 or n8n_secret in KNOWN_WEAK_SECRETS:
            raise RuntimeError(
                "Refusing to start in production: N8N_WEBHOOK_SECRET must be set (>= 16 chars, non-default)."
            )
