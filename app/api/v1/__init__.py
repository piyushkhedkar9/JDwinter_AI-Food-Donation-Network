import os
from apispec import APISpec
from flask import Blueprint, jsonify

from app import db
from app.models import AIUsageLog, Donation, Organization, User
from app.api.v1.admin import admin_bp
from app.api.v1.ai import ai_bp
from app.api.v1.auth import auth_bp
from app.api.v1.deliveries import deliveries_bp
from app.api.v1.distributions import distributions_bp
from app.api.v1.donations import donations_bp
from app.api.v1.ngos import ngos_bp
from app.api.v1.notifications import notifications_bp
from app.api.v1.pickups import pickups_bp
from app.api.v1.reports import reports_bp
from app.api.v1.requests import requests_bp
from app.api.v1.users import users_bp
from app.utils.responses import ok_response

api_v1 = Blueprint("api_v1", __name__, url_prefix="/api/v1")

for sub_bp in (
    auth_bp,
    users_bp,
    donations_bp,
    requests_bp,
    pickups_bp,
    deliveries_bp,
    ngos_bp,
    distributions_bp,
    notifications_bp,
    reports_bp,
    admin_bp,
    ai_bp,
):
    api_v1.register_blueprint(sub_bp)


@api_v1.route("/health", methods=["GET"])
def health():
    return ok_response({
        "project": "FoodBridge - AI-Based Smart Food Donation & Distribution Network",
        "status": "Running Successfully",
        "version": "2.1",
        "database_dialect": db.engine.dialect.name,
        "ai_modules": {
            "rag": "vector-db+llm" if os.getenv("LLM_API_KEY", "").strip() else "local-vector-rag",
            "matching_agent": "enabled",
            "mcp_server": "mcp_server.py",
            "n8n_configured": bool(os.getenv("N8N_WEBHOOK_URL", "").strip()),
        },
        "counts": {
            "users": User.query.count(),
            "donations": Donation.query.count(),
            "verified_ngos": Organization.query.filter_by(verification_status="verified").count(),
            "ai_usage_logs": AIUsageLog.query.count(),
        },
    })


def build_openapi_spec(app) -> dict:
    spec = APISpec(
        title="FoodBridge REST API",
        version="2.1.0",
        openapi_version="3.0.3",
        info={"description": "Modular FoodBridge API v1 for surplus food rescue, geospatial matching, and AI workflows."},
    )
    for rule in app.url_map.iter_rules():
        if rule.rule.startswith("/api/v1"):
            methods = sorted(m for m in rule.methods if m not in ("HEAD", "OPTIONS"))
            operations = {
                m.lower(): {
                    "summary": rule.endpoint.replace("api_v1.", "").replace("_", " "),
                    "responses": {"200": {"description": "Standard {ok, data, error} response"}},
                }
                for m in methods
            }
            spec.path(path=rule.rule, operations=operations)
    return spec.to_dict()
