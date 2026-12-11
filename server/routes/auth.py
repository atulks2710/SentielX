import time
from datetime import timedelta
from threading import Lock

from flask import (
    Blueprint,
    current_app,
    jsonify,
    request,
    session
)

from server.admin_auth import verify_admin_password


auth_bp = Blueprint(
    "auth",
    __name__,
    url_prefix="/api/auth"
)

# Basic in-memory login rate limiting.
_login_attempts = {}
_attempts_lock = Lock()

MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 300


def is_rate_limited(ip_address):
    now = time.time()

    with _attempts_lock:
        attempts = _login_attempts.get(ip_address, [])

        attempts = [
            timestamp
            for timestamp in attempts
            if now - timestamp < LOCKOUT_SECONDS
        ]

        _login_attempts[ip_address] = attempts

        return len(attempts) >= MAX_ATTEMPTS


def record_failed_attempt(ip_address):
    with _attempts_lock:
        _login_attempts.setdefault(
            ip_address, []
        ).append(time.time())


def clear_failed_attempts(ip_address):
    with _attempts_lock:
        _login_attempts.pop(ip_address, None)


# ==========================================
# ADMIN LOGIN
# ==========================================

@auth_bp.route("/login", methods=["POST"])
def admin_login():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "message": "Invalid request."
        }), 400

    username = str(data.get("username", "")).strip()
    password = data.get("password", "")

    if not isinstance(password, str):
        return jsonify({
            "success": False,
            "message": "Invalid credentials."
        }), 400

    ip_address = request.remote_addr or "unknown"

    if is_rate_limited(ip_address):
        return jsonify({
            "success": False,
            "message": "Too many attempts. Try again later."
        }), 429

    if username != "admin" or not verify_admin_password(password):

        record_failed_attempt(ip_address)

        return jsonify({
            "success": False,
            "message": "Invalid username or password."
        }), 401

    clear_failed_attempts(ip_address)

    session.clear()

    session["authenticated"] = True
    session["username"] = "admin"

    session.permanent = True

    current_app.permanent_session_lifetime = timedelta(
        minutes=30
    )

    return jsonify({
        "success": True,
        "message": "Administrator login successful.",
        "username": "admin"
    })


# ==========================================
# ADMIN LOGOUT
# ==========================================

@auth_bp.route("/logout", methods=["POST"])
def admin_logout():

    session.clear()

    return jsonify({
        "success": True,
        "message": "Logged out successfully."
    })


# ==========================================
# CHECK LOGIN STATUS
# ==========================================

@auth_bp.route("/status", methods=["GET"])
def admin_status():

    authenticated = session.get("authenticated") is True

    return jsonify({
        "authenticated": authenticated,
        "username": session.get("username") if authenticated else None
    })


# ==========================================
# AUTHENTICATION DECORATOR
# ==========================================

def admin_required(function):

    from functools import wraps

    @wraps(function)
    def decorated_function(*args, **kwargs):

        if session.get("authenticated") is not True:
            return jsonify({
                "success": False,
                "message": "Administrator authentication required."
            }), 401

        return function(*args, **kwargs)

    return decorated_function