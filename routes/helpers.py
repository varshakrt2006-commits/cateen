from __future__ import annotations

import functools
import os
from typing import Any, Callable, Optional

from flask import jsonify, session


def json_error(message: str, code: int = 400):
    return jsonify({"ok": False, "error": message}), code


def json_ok(data: Optional[dict] = None, **extra):
    body: dict[str, Any] = {"ok": True}
    if data:
        body.update(data)
    body.update(extra)
    return jsonify(body)


def login_required(f: Callable) -> Callable:
    @functools.wraps(f)
    def wrapped(*args, **kwargs):
        uid = session.get("user_id")
        if not uid:
            return json_error("Authentication required", 401)
        return f(*args, **kwargs)

    return wrapped


def admin_required(f: Callable) -> Callable:
    @functools.wraps(f)
    def wrapped(*args, **kwargs):
        uid = session.get("user_id")
        if not uid:
            return json_error("Authentication required", 401)
        if session.get("role") != "admin":
            return json_error("Admin access required", 403)
        return f(*args, **kwargs)

    return wrapped


def admin_email_match(email: str) -> bool:
    admin = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
    return bool(admin and email.strip().lower() == admin)
