"""
auth.py
-------
Simple session-based authentication for the Flask dashboard.
Uses stdlib hashlib (sha-256 + random salt) — no extra dependencies.

Roles:
  admin   – full access, can create users/patients
  doctor  – view all sessions, download reports
  patient – patient portal (separate session key)

Usage in dashboard.py:
    from auth import (login_required, role_required, do_login, do_logout,
                      patient_login_required, do_patient_login, do_patient_logout)
"""

import functools
import logging
from flask import session, redirect, url_for, request, flash
import database

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Doctor / admin decorators
# ---------------------------------------------------------------------------

def login_required(f):
    """Redirect to /login if the doctor/admin is not authenticated."""
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated


def role_required(*roles):
    """Decorator factory – allow only users with one of the given roles."""
    def decorator(f):
        @functools.wraps(f)
        def decorated(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login", next=request.path))
            if session.get("user_role") not in roles:
                return "Forbidden", 403
            return f(*args, **kwargs)
        return decorated
    return decorator


# ---------------------------------------------------------------------------
# Patient portal decorators
# ---------------------------------------------------------------------------

def patient_login_required(f):
    """Redirect to /patient/login if the patient is not authenticated."""
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("patient_id"):
            return redirect(url_for("patient_login", next=request.path))
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Doctor auth helpers
# ---------------------------------------------------------------------------

def do_login(username: str, password: str) -> bool:
    """
    Validate credentials and populate the Flask session.
    Returns True on success, False on failure.
    """
    user = database.get_user_by_username(username)
    if user is None:
        logger.warning("Login failed: unknown user '%s'", username)
        return False
    if not database.check_password(user["password_hash"], password):
        logger.warning("Login failed: wrong password for '%s'", username)
        return False
    session["user_id"]   = user["id"]
    session["username"]  = user["username"]
    session["user_role"] = user["role"]
    logger.info("User '%s' logged in (role=%s)", username, user["role"])
    return True


def do_logout() -> None:
    # Only clear doctor-side keys so a concurrent patient session is unaffected
    for k in ("user_id", "username", "user_role"):
        session.pop(k, None)


# ---------------------------------------------------------------------------
# Patient auth helpers
# ---------------------------------------------------------------------------

def do_patient_login(username: str, password: str) -> bool:
    """
    Validate patient credentials and populate the patient session keys.
    Returns True on success, False on failure.
    """
    rec = database.authenticate_patient(username, password)
    if rec is None:
        logger.warning("Patient login failed: '%s'", username)
        return False
    session["patient_id"]       = rec["patient_id"]
    session["patient_username"] = rec["username"]
    session["patient_name"]     = rec["name"]
    logger.info("Patient '%s' (id=%d) logged in", rec["name"], rec["patient_id"])
    return True


def do_patient_logout() -> None:
    for k in ("patient_id", "patient_username", "patient_name"):
        session.pop(k, None)
