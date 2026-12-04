import os
from typing import Any, Dict, Optional

from flask import Flask
from flask_sqlalchemy import SQLAlchemy

from config import Config

db = SQLAlchemy()


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    db.init_app(app)

    from app.routes.api import api
    from app.routes.web import web

    app.register_blueprint(web)
    app.register_blueprint(api, url_prefix="/api")

    with app.app_context():
        from app import models  # noqa: F401
        from app.services.donation_service import seed_demo_data

        db.create_all()
        if not app.config.get("TESTING", False):
            seed_demo_data()

    return app
