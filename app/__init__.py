import os
from typing import Any, Dict, Optional

from flask import Flask, send_from_directory
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

from config import Config

db = SQLAlchemy()
migrate = Migrate()


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.route("/uploads/<path:filename>")
    def uploaded_file(filename: str):
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

    from app.routes.api import api
    from app.routes.web import web

    app.register_blueprint(web)
    app.register_blueprint(api, url_prefix="/api/v1")

    # Backward-compatible /api/health alias
    @app.route("/api/health")
    def health_alias():
        from app.routes.api import health
        return health()

    with app.app_context():
        from app import models  # noqa: F401
        from app.services.donation_service import seed_demo_data

        db.create_all()
        if not app.config.get("TESTING", False):
            seed_demo_data()

    return app
