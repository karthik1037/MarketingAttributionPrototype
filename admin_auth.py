
import os
import secrets
from functools import wraps

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    abort
)

admin_bp = Blueprint("admin_auth", __name__)


def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if not session.get("admin_authenticated"):
            return redirect(url_for("admin_auth.login"))

        return function(*args, **kwargs)

    return wrapper


@admin_bp.route("/admin/login", methods=["GET", "POST"])
def login():

    error = None

    if request.method == "POST":

        username = request.form.get("username", "")
        password = request.form.get("password", "")

        expected_username = os.environ.get("ADMIN_USERNAME")
        expected_password = os.environ.get("ADMIN_PASSWORD")

        if not expected_username or not expected_password:
            abort(503)

        valid_username = secrets.compare_digest(
            username.encode(),
            expected_username.encode()
        )

        valid_password = secrets.compare_digest(
            password.encode(),
            expected_password.encode()
        )

        if valid_username and valid_password:

            session.clear()
            session["admin_authenticated"] = True
            session["admin_csrf"] = secrets.token_hex(32)

            return redirect(url_for("admin_dashboard"))

        error = "Invalid username or password."

    return render_template(
        "admin_login.html",
        error=error
    )


@admin_bp.route("/admin/logout", methods=["POST"])
@admin_required
def logout():

    token = request.form.get("csrf_token", "")
    expected = session.get("admin_csrf", "")

    if not expected or not secrets.compare_digest(
        token.encode(), expected.encode()
    ):
        abort(403)

    session.clear()

    return redirect(url_for("admin_auth.login"))
