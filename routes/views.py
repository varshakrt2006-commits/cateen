from __future__ import annotations

from flask import Blueprint, redirect, render_template, session, url_for

bp = Blueprint("views", __name__)


def _ctx():
    return {
        "current_user_id": session.get("user_id"),
        "current_role": session.get("role"),
        "current_name": session.get("name"),
    }


@bp.route("/")
def home():
    if session.get("user_id"):
        if session.get("role") == "admin":
            return redirect(url_for("views.admin_dashboard"))
        return redirect(url_for("views.dashboard"))
    return redirect(url_for("views.login"))


@bp.route("/login")
def login():
    if session.get("user_id"):
        if session.get("role") == "admin":
            return redirect(url_for("views.admin_dashboard"))
        return redirect(url_for("views.dashboard"))
    return render_template("login.html", **_ctx())


@bp.route("/signup")
def signup():
    return render_template("signup.html", **_ctx())


@bp.route("/forgot-password")
def forgot_password_page():
    return render_template("forgot-password.html", **_ctx())


@bp.route("/reset-password")
def reset_password_page():
    return render_template("reset-password.html", **_ctx())


@bp.route("/dashboard")
def dashboard():
    if not session.get("user_id") or session.get("role") == "admin":
        return redirect(url_for("views.login"))
    return render_template("dashboard.html", **_ctx())


@bp.route("/cart")
def cart_page():
    if not session.get("user_id") or session.get("role") == "admin":
        return redirect(url_for("views.login"))
    return render_template("cart.html", **_ctx())


@bp.route("/checkout")
def checkout_page():
    if not session.get("user_id") or session.get("role") == "admin":
        return redirect(url_for("views.login"))
    return render_template("checkout.html", **_ctx())


@bp.route("/my-orders")
def my_orders():
    if not session.get("user_id") or session.get("role") == "admin":
        return redirect(url_for("views.login"))
    return render_template("my-orders.html", **_ctx())


@bp.route("/feedback")
def feedback_page():
    if not session.get("user_id") or session.get("role") == "admin":
        return redirect(url_for("views.login"))
    return render_template("feedback.html", **_ctx())


@bp.route("/admin/login")
def admin_login_page():
    if session.get("role") == "admin":
        return redirect(url_for("views.admin_dashboard"))
    return render_template("admin/login.html", **_ctx())


@bp.route("/admin/dashboard")
def admin_dashboard():
    if session.get("role") != "admin":
        return redirect(url_for("views.admin_login_page"))
    return render_template("admin/dashboard.html", **_ctx())


@bp.route("/admin/menu")
def admin_menu():
    if session.get("role") != "admin":
        return redirect(url_for("views.admin_login_page"))
    return render_template("admin/menu.html", **_ctx())


@bp.route("/admin/orders-page")
def admin_orders():
    if session.get("role") != "admin":
        return redirect(url_for("views.admin_login_page"))
    return render_template("admin/orders.html", **_ctx())


@bp.route("/admin/users-page")
def admin_users():
    if session.get("role") != "admin":
        return redirect(url_for("views.admin_login_page"))
    return render_template("admin/users.html", **_ctx())


@bp.route("/admin/feedback-page")
def admin_feedback():
    if session.get("role") != "admin":
        return redirect(url_for("views.admin_login_page"))
    return render_template("admin/feedback.html", **_ctx())
