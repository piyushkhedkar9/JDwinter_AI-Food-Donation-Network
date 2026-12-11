import os
from typing import Any, Dict, Optional

from flask import Flask, send_from_directory
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

from config import Config, validate_production_config

db = SQLAlchemy()
migrate = Migrate()
limiter = Limiter(key_func=get_remote_address)


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    validate_production_config(app.config)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self' https://cdn.jsdelivr.net https://unpkg.com https://tile.openstreetmap.org; "
            "img-src 'self' data: https://tile.openstreetmap.org https://*.tile.openstreetmap.org; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com; "
            "frame-ancestors 'none';",
        )
        return response

    @app.route("/uploads/<path:filename>")
    def uploaded_file(filename: str):
        resp = send_from_directory(
            app.config["UPLOAD_FOLDER"],
            filename,
            as_attachment=True,
            download_name=os.path.basename(filename),
        )
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    from app.cli import register_cli
    from app.routes.api import api
    from app.routes.web import web

    register_cli(app)
    app.register_blueprint(web)
    app.register_blueprint(api, url_prefix="/api/v1")

    @app.route("/api/health")
    def health_alias():
        from app.routes.api import health
        return health()

    with app.app_context():
        from app import models  # noqa: F401
        db.create_all()

    return app
