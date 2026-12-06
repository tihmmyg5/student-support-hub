"""
Student Support Hub - COM7033 Secure Software Development.
Students submit support requests; advisers handle them; a service manager oversees.
"""

import os
import secrets
from datetime import datetime, timedelta, timezone



import click
from flask import Flask, redirect, render_template, url_for
from flask_login import current_user, login_required

import admin
import adviser
import audit
import auth
import cases
import dashboards
import db
import errors
import mfa
import mongo
import resources
from extensions import login_manager
from security import init_security

app = Flask(__name__, instance_relative_config=True)


ENV = os.environ.get("STUDENTHUB_ENV", "development")
# SR13/SR17: the secret key signs the session cookie, so it is never written in the code - no hard-coded secrets
if ENV == "production":
    secret = os.environ.get("STUDENTHUB_SECRET_KEY")
    if not secret:
        raise RuntimeError("Set STUDENTHUB_SECRET_KEY before running in production.")
    if not os.environ.get("MONGODB_URI"):
        raise RuntimeError("Set MONGODB_URI before running in production.")
else:
    secret = secrets.token_hex(32)

# instance/development/ and instance/production/ are completely separate; neither shares files with the other.
DATA_DIR = os.path.join(app.instance_path, ENV)
os.makedirs(DATA_DIR, exist_ok=True)

app.config.update(
    ENV_NAME=ENV,
    SECRET_KEY=secret,
    # One database per role, plus one for the casework they share
    DATABASES={
        "students": os.path.join(DATA_DIR, "students.db"),
        "advisers": os.path.join(DATA_DIR, "advisers.db"),
        "admins": os.path.join(DATA_DIR, "admins.db"),
        "casework": os.path.join(DATA_DIR, "casework.db"),
    },
    # Shared, non-personal data in MongoDB Atlas (cloud). The URI holds a password: env only
    MONGODB_URI=os.environ.get("MONGODB_URI"),
    AUDIT_KEY_FILE=os.path.join(DATA_DIR, "audit.key"),     # key for the MongoDB audit copy, gitignored
    FERNET_KEY_FILE=os.path.join(DATA_DIR, "secret.key"),   # encryption key, gitignored
    MONGODB_DB=f"supporthub_{ENV}",                         # supporthub_development / supporthub_production
    SESSION_COOKIE_SECURE=True,                             # cookie only travels over HTTPS
    SESSION_COOKIE_HTTPONLY=True,                           # Javascript cannot read the cookie
    SESSION_COOKIE_SAMESITE="Lax",                          # Not sent on most cross-site requests
    REMEMBER_COOKIE_SECURE=True,       # Flask-Login's optional cookie: same rules (we never set it)
    REMEMBER_COOKIE_HTTPONLY=True,
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=20),       # idle timeout: Time it takes before session time out
)

db.init_app(app)                       # close databases after each request, add init-db
mongo.init_app(app)                    # MongoDB: add the seed-resources command

login_manager.init_app(app)            # Flask-Login: loads the user on every request
init_security(app)                     # Talisman headers, CSRF, rate limits, 1 MB limit
app.register_blueprint(errors.bp)      # friendly error pages for the whole app
app.register_blueprint(auth.bp)        # /register, /login, /logout, flask create-admin
app.register_blueprint(admin.bp)       # service manager: accounts, statistics, audit log
app.register_blueprint(cases.bp)       # student requests: create, read, update, archive
app.register_blueprint(mfa.bp)         # two-step login: required for the manager, optional for advisers (SR20)
app.register_blueprint(adviser.bp)     # adviser queue and casework
app.register_blueprint(resources.bp)   # public help resources (MongoDB); the manager edits them


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/dashboard")
@login_required
def dashboard():
    """One page per role with the important numbers and links (only the user's own data)."""
    if current_user.role == "admin":                 # the manager's dashboard is the service overview
        return redirect(url_for("admin.home"))
    if current_user.role == "student":
        summary = dashboards.student_summary(current_user.id)
    else:
        summary = dashboards.adviser_summary(current_user)
    return render_template("dashboard.html", summary=summary)

@app.cli.command("purge-closed")
@click.option("--days", default=365, show_default=True, help="Delete cases closed more than this many days ago.")
def purge_closed_command(days):
    """UK GDPR storage limitation: closed and archived cases are not kept for ever."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    old = db.query("casework", "SELECT id FROM cases WHERE status = 'Closed' AND closed_at < ?", (cutoff,))
    for row in old:
        db.execute("casework", "DELETE FROM case_notes WHERE case_id = ?", (row["id"],))
        db.execute("casework", "DELETE FROM cases WHERE id = ?", (row["id"],))
    audit.log_event("purge_closed", f"{len(old)} cases older than {days} days", "system", None)
    click.echo(f"Deleted {len(old)} closed case(s).")


if __name__ == "__main__":
    # ssl_context="adhoc" = HTTPS with a self-signed certificate (development only)
    app.run(host="127.0.0.1", port=5001, debug=False, ssl_context="adhoc")
