"""
Canteen Pre-Order System — Flask application entry point.

Run from project root:
    pip install -r requirements.txt
    cd backend
    python app.py
"""
from __future__ import annotations

import os
import sys

from dotenv import load_dotenv
from flask import Flask
from flask_cors import CORS

# Project root (parent of backend/)
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

load_dotenv(os.path.join(_ROOT, ".env"))

from backend.routes import admin as admin_routes
from backend.routes import auth as auth_routes
from backend.routes import menu as menu_routes
from backend.routes import orders as orders_routes
from backend.routes import views as views_routes


def create_app() -> Flask:
    tpl = os.path.join(_ROOT, "frontend", "templates")
    st = os.path.join(_ROOT, "frontend", "static")
    app = Flask(__name__, template_folder=tpl, static_folder=st, static_url_path="/static")
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only-change-in-production")
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    CORS(
        app,
        supports_credentials=True,
        resources={r"/*": {"origins": "*"}},
    )

    app.register_blueprint(auth_routes.bp)
    app.register_blueprint(menu_routes.bp)
    app.register_blueprint(orders_routes.bp)
    app.register_blueprint(admin_routes.bp)
    app.register_blueprint(views_routes.bp)

    return app


app = create_app()


if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=debug)
