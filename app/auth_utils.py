from functools import wraps
from flask import flash, redirect, session, url_for


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


def role_required(rol_necesar):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("auth.login"))
            if session.get("rol") != rol_necesar:
                flash("Acces interzis pentru rolul tău.", "danger")
                return redirect(url_for("admin_flota.index"))
            return f(*args, **kwargs)
        return decorated
    return decorator
