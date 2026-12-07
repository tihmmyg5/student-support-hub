"""
mfa.py - two-step login (Milestone 8): REQUIRED for the service manager,
optional for advisers (SR20).
After the right password, they must also type the 6-digit code from an authenticator app
(TOTP). The secret is stored encrypted, like case text.
"""
import re

import pyotp
import segno
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user

import audit
import auth
import crypto
import db
from extensions import limiter
from security import role_required

bp = Blueprint("mfa", __name__)

# Pages the service manager may still open before 2-step login is set up (SR20)
ALLOWED_BEFORE_MFA = {"mfa.setup", "mfa.verify", "auth.login", "auth.logout", "static"}

SAVE_SECRET = {
    "advisers": "UPDATE advisers SET totp_secret = ?, totp_enabled = ? WHERE id = ?",
    "admins": "UPDATE admins SET totp_secret = ?, totp_enabled = ? WHERE id = ?",
}


@bp.before_app_request
def require_manager_mfa():
    """The service manager controls every adviser account and the audit log, so 2-step login is
    required, not optional (NIST SP 800-63B): until it is set up, only setup and log out work (SR20)."""
    if (current_user.is_authenticated and current_user.role == "admin"
            and not current_user.totp_enabled and request.endpoint not in ALLOWED_BEFORE_MFA):
        flash("The service manager account must use 2-step login. Set it up to continue.", "error")
        return redirect(url_for("mfa.setup"))
    return None




def code_is_valid(secret, code):
    code = (code or "").replace(" ", "")
    return bool(re.fullmatch(r"[0-9]{6}", code)) and pyotp.TOTP(secret).verify(code, valid_window=1)


@bp.route("/login/mfa", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])   # slows guessing the 6-digit code (SR19, SR20)
def verify():
    pending = session.get("mfa_pending")
    if not pending:
        return redirect(url_for("auth.login"))
    table = auth.ROLE_DB[pending["role"]]
    account = db.query(table, auth.FIND_BY_ID[table], (pending["id"],), one=True)
    if account is None:
        session.clear()
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        if code_is_valid(crypto.decrypt(account["totp_secret"]), request.form.get("code")):
            return auth.start_session(pending["role"], account)
        audit.log_event("mfa_failed", f"{pending['role']}:{account['id']}", pending["role"], account["id"])
        flash("That code did not match. Try the newest code in your app.", "error")
    return render_template("mfa_verify.html")


@bp.route("/account/mfa", methods=["GET", "POST"])
@role_required("adviser", "admin")
def setup():
    table = current_user.table
    if request.method == "POST":
        secret = session.get("mfa_new_secret")
        if not secret:
            abort(400)
        if code_is_valid(secret, request.form.get("code")):
            db.execute(table, SAVE_SECRET[table], (crypto.encrypt(secret), 1, current_user.id))
            session.pop("mfa_new_secret")
            audit.log_event("mfa_enabled")
            flash("Two-step login is on.", "success")
            return redirect(url_for("dashboard"))
        flash("That code did not match. Try again.", "error")
    else:
        session["mfa_new_secret"] = pyotp.random_base32()
    secret = session["mfa_new_secret"]
    uri = pyotp.TOTP(secret).provisioning_uri(name=current_user.username, issuer_name="Student Support Hub")
    # QR code made on the server as an inline image (no external QR service sees the secret; CSP allows data: images)
    qr = segno.make(uri, error="m").svg_data_uri(scale=5)
    return render_template("mfa_setup.html", secret=secret, qr=qr)