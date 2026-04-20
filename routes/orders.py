from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from flask import Blueprint, request, session

from backend.routes.helpers import admin_required, json_error, json_ok
from backend.services import firebase_service as fb
from backend.services.email_service import send_email

bp = Blueprint("orders", __name__)

STATUSES = {"Pending", "Preparing", "Ready", "Completed", "Cancelled"}


def _next_token() -> int:
    meta = fb.get("meta/order_token") or {}
    n = int(meta.get("last", 0)) + 1
    fb.put("meta/order_token", {"last": n})
    return n


def _get_user_email(user_id: str) -> Optional[str]:
    u = fb.get(f"users/{user_id}")
    if not u:
        return None
    return (u.get("email") or "").strip() or None


def _send_order_placed_email(to: str, order: dict) -> None:
    lines = []
    for it in order.get("items") or []:
        lines.append(
            f"  - {it.get('name')} x {it.get('quantity')} @ {it.get('price')}"
        )
    body = (
        f"Order {order.get('order_id')}\n\n"
        f"Pickup: {order.get('pickup_time')}\n"
        f"Payment: {order.get('payment_method')}\n"
        f"Total: {order.get('total_price')}\n\n"
        f"Items:\n" + "\n".join(lines)
    )
    try:
        send_email(
            to,
            f"Canteen order confirmed — {order.get('order_id')}",
            body,
        )
    except Exception:
        pass


def _send_ready_email(to: str, order_id: str, token: Optional[int]) -> None:
    body = (
        f"Your order {order_id} is ready for pickup.\n"
        f"Token: {token or '—'}\n"
        "Thank you for ordering with us!"
    )
    try:
        send_email(to, f"Order {order_id} is ready", body)
    except Exception:
        pass


@bp.route("/order", methods=["POST"])
def place_order():
    try:
        uid = session.get("user_id")
        if not uid:
            return json_error("Authentication required", 401)

        user = fb.get(f"users/{uid}")
        if not user or user.get("blocked"):
            return json_error("Invalid user", 403)

        body = request.get_json(force=True, silent=True) or {}
        items_in = body.get("items") or []
        pickup_time = (body.get("pickup_time") or "").strip()
        payment_method = (body.get("payment_method") or "cash").strip().lower()
        coupon_code = (body.get("coupon_code") or "").strip().upper()

        if payment_method not in ("cash", "upi"):
            return json_error("Payment must be cash or upi")
        if not pickup_time:
            return json_error("Pickup time is required")
        if not isinstance(items_in, list) or not items_in:
            return json_error("Cart is empty")

        line_items: list[dict[str, Any]] = []
        subtotal = 0.0

        for row in items_in:
            iid = (row.get("item_id") or "").strip()
            qty = int(row.get("quantity") or 0)
            if qty < 1:
                continue
            m = fb.get(f"menu/{iid}")
            if not m:
                return json_error(f"Menu item not found: {iid}", 400)
            if not m.get("availability", True):
                return json_error(f"Out of stock: {m.get('name')}", 400)
            price = float(m.get("price") or 0)
            subtotal += price * qty
            line_items.append(
                {
                    "item_id": iid,
                    "name": m.get("name"),
                    "price": price,
                    "quantity": qty,
                }
            )

        if not line_items:
            return json_error("No valid line items")

        discount = 0.0
        if coupon_code:
            c = fb.get(f"coupons/{coupon_code}")
            if c and c.get("active", True):
                pct = float(c.get("discount_percent") or 0)
                discount = round(subtotal * (pct / 100.0), 2)

        total = round(max(0.0, subtotal - discount), 2)
        order_id = fb.generate_id("ORD-")
        token_number = _next_token()
        now = datetime.now(timezone.utc).isoformat()

        order_doc: dict[str, Any] = {
            "order_id": order_id,
            "user_id": uid,
            "items": line_items,
            "subtotal": subtotal,
            "discount": discount,
            "coupon_code": coupon_code or None,
            "total_price": total,
            "status": "Pending",
            "pickup_time": pickup_time,
            "payment_method": payment_method,
            "created_at": now,
            "token_number": token_number,
        }

        fb.put(f"orders/{order_id}", order_doc)
        fb.put(f"user_orders/{uid}/{order_id}", True)

        email = _get_user_email(uid)
        if email:
            _send_order_placed_email(email, order_doc)

        return json_ok({"order": order_doc})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/orders/<user_id>", methods=["GET"])
def list_user_orders(user_id: str):
    try:
        uid = session.get("user_id")
        role = session.get("role")
        if not uid:
            return json_error("Authentication required", 401)
        if uid != user_id and role != "admin":
            return json_error("Forbidden", 403)

        index = fb.get(f"user_orders/{user_id}") or {}
        order_ids = list(index.keys()) if isinstance(index, dict) else []

        orders: list[dict] = []
        for oid in order_ids:
            o = fb.get(f"orders/{oid}")
            if o:
                o["order_id"] = oid
                orders.append(o)

        orders.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        return json_ok({"orders": orders})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/order/status/<order_id>", methods=["PUT"])
@admin_required
def update_order_status(order_id: str):
    try:
        body = request.get_json(force=True, silent=True) or {}
        status = (body.get("status") or "").strip()
        if status not in STATUSES:
            return json_error("Invalid status")

        existing = fb.get(f"orders/{order_id}")
        if not existing:
            return json_error("Order not found", 404)

        prev = existing.get("status")
        fb.patch(f"orders/{order_id}", {"status": status})

        if status == "Ready" and prev != "Ready":
            uid = existing.get("user_id")
            email = _get_user_email(uid) if uid else None
            if email:
                _send_ready_email(
                    email,
                    order_id,
                    existing.get("token_number"),
                )

        return json_ok(
            {
                "order_id": order_id,
                "status": status,
            }
        )
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/order/cancel/<order_id>", methods=["POST"])
def cancel_order(order_id: str):
    try:
        uid = session.get("user_id")
        if not uid:
            return json_error("Authentication required", 401)

        existing = fb.get(f"orders/{order_id}")
        if not existing:
            return json_error("Order not found", 404)
        if existing.get("user_id") != uid and session.get("role") != "admin":
            return json_error("Forbidden", 403)
        if existing.get("status") != "Pending":
            return json_error("Only pending orders can be cancelled", 400)

        fb.patch(f"orders/{order_id}", {"status": "Cancelled"})
        return json_ok({"order_id": order_id, "status": "Cancelled"})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/order/<order_id>/qr.png", methods=["GET"])
def order_qr(order_id: str):
    try:
        from io import BytesIO

        import qrcode
        from flask import send_file

        existing = fb.get(f"orders/{order_id}")
        if not existing:
            return json_error("Order not found", 404)
        uid = session.get("user_id")
        if existing.get("user_id") != uid and session.get("role") != "admin":
            return json_error("Forbidden", 403)

        payload = f"CANTEEN:{order_id}"
        img = qrcode.make(payload)
        buf = BytesIO()
        img.save(buf, "PNG")
        buf.seek(0)
        return send_file(buf, mimetype="image/png", download_name=f"{order_id}.png")
    except Exception as e:
        return json_error(str(e) or "Server error", 500)
