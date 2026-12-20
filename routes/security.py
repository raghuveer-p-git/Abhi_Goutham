"""Security helpers: CSRF protection, authentication decorators, and safe redirects."""

import secrets
from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import abort, current_app, jsonify, redirect, request, session, url_for


def generate_csrf_token() -> str:
    """Return or generate a per-session CSRF token."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf_request() -> None:
    """Validate CSRF token on state-changing requests unless explicitly disabled in test config."""
    if not current_app.config.get("WTF_CSRF_ENABLED", True):
        return
    if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
        return

    session_token = session.get("_csrf_token")
    submitted_token = (
        request.headers.get("X-CSRF-Token")
        or request.form.get("csrf_token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
    )

    if not session_token or not submitted_token or not secrets.compare_digest(
        str(session_token), str(submitted_token)
    ):
        if request.path.startswith("/api/"):
            abort(403, description="Invalid or missing CSRF token.")
        abort(403, description="CSRF validation failed. Please refresh the page and try again.")


def login_required(view):
    """Require an authenticated administrator session."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "admin_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    """Require admin role authorization."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "admin_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("auth.login"))
        if session.get("role") != "admin":
            if request.path.startswith("/api/"):
                return jsonify({"error": "Administrator privileges required."}), 403
            abort(403, description="Administrator privileges required.")
        return view(*args, **kwargs)
    return wrapped


def is_safe_url(target: str) -> bool:
    """Verify redirect target stays on the same host."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc
