from __future__ import annotations

import bcrypt
import secrets
from datetime import datetime, timezone
from typing import Any, Optional

from flask import Blueprint, request, session

from backend.models import validators
from backend.routes.helpers import admin_email_match, json_error, json_ok
from backend.services import firebase_service as fb
from backend.services.email_service import send_email

bp = Blueprint("auth", __name__)


def _user_public(user: dict) -> dict:
    return {
        "user_id": user.get("user_id"),
        "name": user.get("name"),
        "email": user.get("email"),
        "phone": user.get("phone"),
        "role": user.get("role", "user"),
    }


def _get_user_by_email(email: str) -> Optional[tuple[str, dict]]:
    key = fb.encode_email_key(email)
    user_id = fb.get(f"users_by_email/{key}")
    if not user_id:
        return None
    data = fb.get(f"users/{user_id}")
    if not data:
        return None
    data["user_id"] = user_id
    return user_id, data


@bp.route("/signup", methods=["POST"])
def signup():
    try:
        body = request.get_json(force=True, silent=True) or {}
        name = (body.get("name") or "").strip()
        email = (body.get("email") or "").strip()
        phone = (body.get("phone") or "").strip()
        password = body.get("password") or ""

        ok, err = validators.validate_name(name)
        if not ok:
            return json_error(err or "Invalid name")
        ok, err = validators.validate_email(email)
        if not ok:
            return json_error(err or "Invalid email")
        ok, err = validators.validate_phone(phone)
        if not ok:
            return json_error(err or "Invalid phone")
        ok, err = validators.validate_password(password)
        if not ok:
            return json_error(err or "Invalid password")

        if _get_user_by_email(email):
            return json_error("An account with this email already exists")

        pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode(
            "utf-8"
        )
        role = "admin" if admin_email_match(email) else "user"
        user_payload: dict[str, Any] = {
            "name": name,
            "email": email.lower(),
            "phone": phone,
            "password_hash": pw_hash,
            "role": role,
            "blocked": False,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        user_id = fb.push("users", user_payload)
        fb.patch(f"users/{user_id}", {"user_id": user_id})
        fb.put(f"users_by_email/{fb.encode_email_key(email)}", user_id)

        session["user_id"] = user_id
        session["role"] = role
        session["name"] = name
        user_payload["user_id"] = user_id
        return json_ok({"user": _user_public(user_payload)})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/login", methods=["POST"])
def login():
    try:
        body = request.get_json(force=True, silent=True) or {}
        email = (body.get("email") or "").strip().lower()
        password = body.get("password") or ""

        if not email:
            return json_error("Email is required")
        ok, err = validators.validate_email(email)
        if not ok:
            return json_error("Invalid email")

        found = _get_user_by_email(email)
        if not found:
            return json_error("User not found", 404)

        user_id, user = found
        if user.get("blocked"):
            return json_error("Your account has been blocked", 403)

        stored = user.get("password_hash") or ""
        if not bcrypt.checkpw(password.encode("utf-8"), stored.encode("utf-8")):
            return json_error("Wrong password", 401)

        session["user_id"] = user_id
        session["role"] = user.get("role", "user")
        session["name"] = user.get("name", "")
        return json_ok({"user": _user_public(user)})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return json_ok()


@bp.route("/session", methods=["GET"])
def session_info():
    uid = session.get("user_id")
    if not uid:
        return json_ok({"user": None})
    user = fb.get(f"users/{uid}")
    if not user:
        session.clear()
        return json_ok({"user": None})
    user["user_id"] = uid
    return json_ok({"user": _user_public(user)})


@bp.route("/forgot-password", methods=["POST"])
def forgot_password():
    try:
        body = request.get_json(force=True, silent=True) or {}
        email = (body.get("email") or "").strip().lower()
        ok, err = validators.validate_email(email)
        if not ok:
            return json_error("Invalid email")

        found = _get_user_by_email(email)
        if not found:
            # Do not reveal whether email exists
            return json_ok(
                {
                    "message": "If an account exists for this email, a reset link has been sent."
                }
            )

        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc).timestamp() + 3600
        fb.put(
            f"password_resets/{token}",
            {"email": email, "expires": expires},
        )

        base = (request.host_url or "").rstrip("/")
        link = f"{base}/reset-password?token={token}"
        try:
            send_email(
                email,
                "Canteen — reset your password",
                f"Use this link to reset your password (valid 1 hour):\n\n{link}\n\n"
                "If you did not request this, ignore this email.",
                html=f'<p>Reset your password:</p><p><a href="{link}">{link}</a></p>',
            )
        except Exception:
            # SMTP not configured in dev
            pass

        return json_ok(
            {
                "message": "If an account exists for this email, a reset link has been sent."
            }
        )
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/reset-password", methods=["POST"])
def reset_password():
    try:
        body = request.get_json(force=True, silent=True) or {}
        token = (body.get("token") or "").strip()
        password = body.get("password") or ""
        if not token:
            return json_error("Token is required")
        ok, err = validators.validate_password(password)
        if not ok:
            return json_error(err or "Invalid password")

        data = fb.get(f"password_resets/{token}")
        if not data:
            return json_error("Invalid or expired reset link", 400)
        if datetime.now(timezone.utc).timestamp() > float(data.get("expires", 0)):
            fb.delete(f"password_resets/{token}")
            return json_error("Invalid or expired reset link", 400)

        email = (data.get("email") or "").lower()
        found = _get_user_by_email(email)
        if not found:
            return json_error("User not found", 404)
        user_id, _ = found
        pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode(
            "utf-8"
        )
        fb.patch(f"users/{user_id}", {"password_hash": pw_hash})
        fb.delete(f"password_resets/{token}")
        return json_ok({"message": "Password updated. You can log in now."})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/validate-reset-token", methods=["GET"])
def validate_reset_token():
    token = (request.args.get("token") or "").strip()
    if not token:
        return json_error("Token is required")
    data = fb.get(f"password_resets/{token}")
    if not data:
        return json_error("Invalid or expired token", 400)
    if datetime.now(timezone.utc).timestamp() > float(data.get("expires", 0)):
        return json_error("Invalid or expired token", 400)
    return json_ok({"valid": True})
