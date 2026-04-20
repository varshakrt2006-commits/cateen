from __future__ import annotations

from flask import Blueprint, redirect, render_template, request, session, url_for

from backend.routes.helpers import admin_required, json_error, json_ok
from backend.services import firebase_service as fb

bp = Blueprint("menu", __name__)

ALLOWED_CATEGORIES = {"Meals", "Snacks", "Beverages"}
ALLOWED_VEG = {"veg", "non_veg"}


def _page_ctx():
    return {
        "current_user_id": session.get("user_id"),
        "current_role": session.get("role"),
        "current_name": session.get("name"),
    }


def _wants_json() -> bool:
    if request.args.get("format") == "json":
        return True
    accept = request.headers.get("Accept", "")
    parts = [p.strip().split(";")[0].lower() for p in accept.split(",") if p.strip()]
    return bool(parts and parts[0] == "application/json")


def _normalize_item(item_id: str, data: dict) -> dict:
    if not data:
        return {}
    out = dict(data)
    out["item_id"] = item_id
    out["name"] = out.get("name") or ""
    out["category"] = out.get("category") or "Meals"
    out["price"] = float(out.get("price") or 0)
    out["image_url"] = out.get("image_url") or ""
    out["availability"] = bool(out.get("availability", True))
    out["veg_type"] = out.get("veg_type") or "veg"
    return out


@bp.route("/menu", methods=["GET"])
def get_menu():
    """JSON API when ?format=json or Accept prefers application/json; else menu page HTML."""
    try:
        raw = fb.get("menu") or {}
        items = []
        if isinstance(raw, dict):
            for item_id, data in raw.items():
                if isinstance(data, dict):
                    items.append(_normalize_item(item_id, data))

        if _wants_json():
            return json_ok({"items": items})

        if not session.get("user_id") or session.get("role") == "admin":
            return redirect(url_for("views.login"))
        return render_template("menu.html", **_page_ctx())
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/menu", methods=["POST"])
@admin_required
def create_menu_item():
    try:
        body = request.get_json(force=True, silent=True) or {}
        name = (body.get("name") or "").strip()
        category = (body.get("category") or "Meals").strip()
        price = body.get("price")
        image_url = (body.get("image_url") or "").strip()
        availability = bool(body.get("availability", True))
        veg_type = (body.get("veg_type") or "veg").strip().lower()

        if len(name) < 2:
            return json_error("Name is required")
        if category not in ALLOWED_CATEGORIES:
            return json_error("Invalid category")
        try:
            price_f = float(price)
        except (TypeError, ValueError):
            return json_error("Invalid price")
        if price_f < 0:
            return json_error("Invalid price")
        if veg_type not in ALLOWED_VEG:
            return json_error("veg_type must be veg or non_veg")

        payload = {
            "name": name,
            "category": category,
            "price": price_f,
            "image_url": image_url,
            "availability": availability,
            "veg_type": veg_type,
        }
        item_id = fb.push("menu", payload)
        fb.patch(f"menu/{item_id}", {"item_id": item_id})
        payload["item_id"] = item_id
        return json_ok({"item": payload})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/menu/<item_id>", methods=["PUT"])
@admin_required
def update_menu_item(item_id: str):
    try:
        existing = fb.get(f"menu/{item_id}")
        if not existing:
            return json_error("Item not found", 404)
        body = request.get_json(force=True, silent=True) or {}
        name = body.get("name")
        category = body.get("category")
        price = body.get("price")
        image_url = body.get("image_url")
        availability = body.get("availability")
        veg_type = body.get("veg_type")

        patch: dict = {}
        if name is not None:
            name = str(name).strip()
            if len(name) < 2:
                return json_error("Invalid name")
            patch["name"] = name
        if category is not None:
            category = str(category).strip()
            if category not in ALLOWED_CATEGORIES:
                return json_error("Invalid category")
            patch["category"] = category
        if price is not None:
            try:
                price_f = float(price)
            except (TypeError, ValueError):
                return json_error("Invalid price")
            if price_f < 0:
                return json_error("Invalid price")
            patch["price"] = price_f
        if image_url is not None:
            patch["image_url"] = str(image_url).strip()
        if availability is not None:
            patch["availability"] = bool(availability)
        if veg_type is not None:
            vt = str(veg_type).strip().lower()
            if vt not in ALLOWED_VEG:
                return json_error("veg_type must be veg or non_veg")
            patch["veg_type"] = vt

        if not patch:
            return json_error("No fields to update")
        fb.patch(f"menu/{item_id}", patch)
        merged = {**existing, **patch, "item_id": item_id}
        return json_ok({"item": merged})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/menu/<item_id>", methods=["DELETE"])
@admin_required
def delete_menu_item(item_id: str):
    try:
        existing = fb.get(f"menu/{item_id}")
        if not existing:
            return json_error("Item not found", 404)
        fb.delete(f"menu/{item_id}")
        return json_ok({"deleted": item_id})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)


@bp.route("/menu/<item_id>/availability", methods=["PATCH"])
@admin_required
def toggle_availability(item_id: str):
    try:
        existing = fb.get(f"menu/{item_id}")
        if not existing:
            return json_error("Item not found", 404)
        body = request.get_json(force=True, silent=True) or {}
        availability = bool(body.get("availability", not existing.get("availability")))
        fb.patch(f"menu/{item_id}", {"availability": availability})
        return json_ok({"item_id": item_id, "availability": availability})
    except Exception as e:
        return json_error(str(e) or "Server error", 500)
