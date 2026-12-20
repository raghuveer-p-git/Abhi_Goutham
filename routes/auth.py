"""Authentication and admin settings routes."""

from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db, log_activity
from routes.security import is_safe_url, login_required


auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate an administrator into the system."""
    if "admin_id" in session:
        return redirect(url_for("analytics.dashboard"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if not username or not password:
            flash("Please enter both username and password.", "danger")
            return render_template("login.html"), 400

        db = get_db()
        admin = db.execute(
            "SELECT * FROM admin WHERE username = ?", (username,)
        ).fetchone()

        if admin is None or not check_password_hash(admin["password_hash"], password):
            flash("Invalid username or password.", "danger")
            return render_template("login.html"), 401

        session.clear()
        session.permanent = True
        session["admin_id"] = admin["id"]
        session["username"] = admin["username"]
        session["full_name"] = admin["full_name"]
        session["role"] = admin["role"]
        session["theme"] = admin["theme_preference"]
        session["water_effect"] = bool(admin["water_effect_enabled"])

        db.execute(
            "UPDATE admin SET last_login = datetime('now') WHERE id = ?",
            (admin["id"],),
        )
        log_activity(db, admin["username"], "Admin Login", "Signed into administrator console")
        db.commit()

        next_url = request.args.get("next") or request.form.get("next")
        if next_url and is_safe_url(next_url):
            return redirect(next_url)
        return redirect(url_for("analytics.dashboard"))

    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    """Clear the authenticated session securely."""
    username = session.get("username", "admin")
    db = get_db()
    log_activity(db, username, "Admin Logout", "Signed out of session")
    db.commit()
    session.clear()
    flash("You have been securely logged out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    """Manage admin profile, UI preferences, and password."""
    db = get_db()
    admin_id = session["admin_id"]
    admin = db.execute("SELECT * FROM admin WHERE id = ?", (admin_id,)).fetchone()

    if request.method == "POST":
        action = request.form.get("action", "profile")

        if action == "profile":
            full_name = (request.form.get("full_name") or "").strip()
            email = (request.form.get("email") or "").strip()
            theme = request.form.get("theme_preference", "light")
            water_enabled = 1 if request.form.get("water_effect_enabled") == "on" else 0

            if not full_name or not email:
                flash("Full name and email are required.", "danger")
                return redirect(url_for("auth.settings"))
            if theme not in ("light", "dark"):
                theme = "light"

            db.execute(
                """
                UPDATE admin
                SET full_name = ?, email = ?, theme_preference = ?, water_effect_enabled = ?
                WHERE id = ?
                """,
                (full_name, email, theme, water_enabled, admin_id),
            )
            log_activity(db, session["username"], "Settings Updated", "Updated profile and UI preferences")
            db.commit()

            session["full_name"] = full_name
            session["theme"] = theme
            session["water_effect"] = bool(water_enabled)
            flash("Profile and preferences updated.", "success")
            return redirect(url_for("auth.settings"))

        if action == "password":
            current_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            confirm_pw = request.form.get("confirm_password") or ""

            if not check_password_hash(admin["password_hash"], current_pw):
                flash("Current password is incorrect.", "danger")
                return redirect(url_for("auth.settings"))
            if len(new_pw) < 8:
                flash("New password must be at least 8 characters long.", "danger")
                return redirect(url_for("auth.settings"))
            if new_pw != confirm_pw:
                flash("New password and confirmation do not match.", "danger")
                return redirect(url_for("auth.settings"))

            db.execute(
                "UPDATE admin SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_pw), admin_id),
            )
            log_activity(db, session["username"], "Password Changed", "Administrator updated account password")
            db.commit()
            flash("Password updated successfully.", "success")
            return redirect(url_for("auth.settings"))

    return render_template("settings.html", admin=dict(admin))


@auth_bp.route("/api/settings/preferences", methods=["POST"])
@login_required
def update_preferences_api():
    """Persist theme or water-ripple toggle via AJAX."""
    data = request.get_json(silent=True) or {}
    db = get_db()
    admin_id = session["admin_id"]

    theme = data.get("theme")
    if theme in ("light", "dark"):
        db.execute("UPDATE admin SET theme_preference = ? WHERE id = ?", (theme, admin_id))
        session["theme"] = theme

    if "water_effect" in data:
        enabled = 1 if bool(data["water_effect"]) else 0
        db.execute("UPDATE admin SET water_effect_enabled = ? WHERE id = ?", (enabled, admin_id))
        session["water_effect"] = bool(enabled)

    db.commit()
    return jsonify(
        {
            "status": "ok",
            "theme": session.get("theme", "light"),
            "water_effect": session.get("water_effect", True),
        }
    )
