from __future__ import annotations

import bcrypt
import os
from datetime import date, datetime, timezone

from flask import Blueprint, redirect, request, session, url_for

from backend.models import validators
from backend.routes.helpers import admin_required, json_error, json_ok
from backend.services import firebase_service as fb

bp = Blueprint("admin", __name__)


def _today_iso_prefix() -> str:
    return date.today().isoformat()


def _wants_html() -> bool:
    if request.args.get("format") == "json":
        return False
    accept = (request.headers.get("Accept") or "").lower()
    return "text/html" in accept and "application/json" not in accept


@bp.route("/admin/login", methods=["POST"])
def admin_login():
    try:
        body = request.get_json(force=True, silent=True) or {}
        email = (body.get("email") or "").strip().lower()
        password = body.get("password") or ""

        if not email:
            return json_error("Email is required")
        ok, err = validators.validate_email(email)
        if not ok:
            return json_error("Invalid email")

        key = fb.encode_email_key(email)
        user_id = fb.get(f"users_by_email/{key}")
        if not user_id:
            return json_error("User not found", 404)
        user = fb.get(f"users/{user_id}")
        if not user:
            return json_error("User not found", 404)
        if user.get("role") != "admin":
            return json_error("Admin access required", 403)
        if user.get("blocked"):
            return json_error("Account blocked", 403)

        stored = user.get("password_hash") or ""
        if not bcrypt.checkpw(password.encode("utf-8"), stored.encode("utf-8")):
            return json_error("Wrong password", 401)

        session["user_id"] = user_id
        session["role"] = "admin"
        session["name"] = user.get("name", "")
        user["user_id"] = user_id
        return json_ok(
            {
                "user": {
                    "user_id": user_id,
                    "name": user.get("name"),
                    "email": user.get("email"),
                    "role": "admin",
                }
            }
        )
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/admin/stats", methods=["GET"])
@admin_required
def admin_stats():
    try:
        users_raw = fb.get("users") or {}
        total_users = len(users_raw) if isinstance(users_raw, dict) else 0

        orders_raw = fb.get("orders") or {}
        total_orders = len(orders_raw) if isinstance(orders_raw, dict) else 0

        today = _today_iso_prefix()
        revenue_today = 0.0
        item_counts: dict[str, float] = {}

        if isinstance(orders_raw, dict):
            for oid, o in orders_raw.items():
                if not isinstance(o, dict):
                    continue
                created = (o.get("created_at") or "")[:10]
                status = o.get("status")
                if created == today and status not in ("Cancelled", None):
                    revenue_today += float(o.get("total_price") or 0)
                for it in o.get("items") or []:
                    if not isinstance(it, dict):
                        continue
                    name = (it.get("name") or it.get("item_id") or "?")[:80]
                    q = float(it.get("quantity") or 0)
                    item_counts[name] = item_counts.get(name, 0) + q

        most_ordered = sorted(
            item_counts.items(), key=lambda x: x[1], reverse=True
        )[:10]

        return json_ok(
            {
                "total_users": total_users,
                "total_orders": total_orders,
                "today_revenue": round(revenue_today, 2),
                "most_ordered": [{"name": n, "quantity": q} for n, q in most_ordered],
            }
        )
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/admin/users", methods=["GET"])
@admin_required
def list_users():
    try:
        if _wants_html():
            return redirect(url_for("views.admin_users"))
        users_raw = fb.get("users") or {}
        out = []
        if isinstance(users_raw, dict):
            for uid, u in users_raw.items():
                if not isinstance(u, dict):
                    continue
                out.append(
                    {
                        "user_id": uid,
                        "name": u.get("name"),
                        "email": u.get("email"),
                        "phone": u.get("phone"),
                        "role": u.get("role", "user"),
                        "blocked": bool(u.get("blocked")),
                        "created_at": u.get("created_at"),
                    }
                )
        out.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        return json_ok({"users": out})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/admin/users/<user_id>/block", methods=["PATCH"])
@admin_required
def block_user(user_id: str):
    try:
        body = request.get_json(force=True, silent=True) or {}
        blocked = bool(body.get("blocked", True))
        existing = fb.get(f"users/{user_id}")
        if not existing:
            return json_error("User not found", 404)
        if existing.get("role") == "admin":
            return json_error("Cannot block admin accounts", 400)
        fb.patch(f"users/{user_id}", {"blocked": blocked})
        return json_ok({"user_id": user_id, "blocked": blocked})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/admin/orders", methods=["GET"])
@admin_required
def list_all_orders():
    try:
        if _wants_html():
            return redirect(url_for("views.admin_orders"))
        status_filter = (request.args.get("status") or "").strip()
        date_filter = (request.args.get("date") or "").strip()

        orders_raw = fb.get("orders") or {}
        orders: list[dict] = []
        if isinstance(orders_raw, dict):
            for oid, o in orders_raw.items():
                if not isinstance(o, dict):
                    continue
                row = dict(o)
                row["order_id"] = oid
                created = row.get("created_at") or ""
                if status_filter and row.get("status") != status_filter:
                    continue
                if date_filter and created[:10] != date_filter:
                    continue
                orders.append(row)

        orders.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        return json_ok({"orders": orders})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/admin/coupons", methods=["POST"])
@admin_required
def create_coupon():
    try:
        body = request.get_json(force=True, silent=True) or {}
        code = (body.get("code") or "").strip().upper()
        pct = body.get("discount_percent")
        active = bool(body.get("active", True))
        if len(code) < 3:
            return json_error("Coupon code is required")
        try:
            pct_f = float(pct)
        except (TypeError, ValueError):
            return json_error("Invalid discount")
        if pct_f <= 0 or pct_f > 100:
            return json_error("Discount must be between 0 and 100")
        fb.put(f"coupons/{code}", {"discount_percent": pct_f, "active": active})
        return json_ok({"coupon": {"code": code, "discount_percent": pct_f, "active": active}})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/feedback", methods=["POST"])
def submit_feedback():
    try:
        uid = session.get("user_id")
        if not uid:
            return json_error("Authentication required", 401)
        body = request.get_json(force=True, silent=True) or {}
        rating = int(body.get("rating") or 0)
        comment = (body.get("comment") or "").strip()
        if rating < 1 or rating > 5:
            return json_error("Rating must be 1–5")
        if len(comment) > 2000:
            return json_error("Comment too long")
        rid = fb.push(
            "feedback",
            {
                "user_id": uid,
                "rating": rating,
                "comment": comment,
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return json_ok({"id": rid})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/admin/feedback", methods=["GET"])
@admin_required
def list_feedback():
    try:
        if _wants_html():
            return redirect(url_for("views.admin_feedback"))
        raw = fb.get("feedback") or {}
        rows = []
        if isinstance(raw, dict):
            for fid, row in raw.items():
                if isinstance(row, dict):
                    r = dict(row)
                    r["id"] = fid
                    rows.append(r)
        rows.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        return json_ok({"feedback": rows})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/public-config", methods=["GET"])
def public_config():
    """Non-secret Firebase client settings for optional real-time JS SDK."""
    return json_ok(
        {
            "firebase": {
                "apiKey": os.getenv("FIREBASE_API_KEY", ""),
                "databaseURL": os.getenv("FIREBASE_DATABASE_URL", ""),
                "authDomain": os.getenv("FIREBASE_AUTH_DOMAIN", ""),
                "projectId": os.getenv("FIREBASE_PROJECT_ID", ""),
                "storageBucket": os.getenv("FIREBASE_STORAGE_BUCKET", ""),
                "messagingSenderId": os.getenv("FIREBASE_MESSAGING_SENDER_ID", ""),
                "appId": os.getenv("FIREBASE_APP_ID", ""),
            }
        }
    )
