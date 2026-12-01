"""
Student Support Hub - COM7033 Secure Software Development.
Students submit support requests; advisers handle them; a service manager oversees.
"""

import os
import secrets
from datetime import timedelta

from flask import Flask, render_template

import db
import errors
import mongo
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
    MONGODB_DB=f"supporthub_{ENV}",                         # supporthub_development / supporthub_production
    SESSION_COOKIE_SECURE=True,                             # cookie only travels over HTTPS
    SESSION_COOKIE_HTTPONLY=True,                           # Javascript cannot read the cookie
    SESSION_COOKIE_SAMESITE="Lax",                          # Not sent on most cross-site requests
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=20),       # idle timeout: Time it takes before session time out
)

db.init_app(app)                       # close databases after each request, add init-db
mongo.init_app(app)                    # MongoDB: add the seed-resources command

init_security(app)                     # Talisman headers, CSRF, rate limits, 1 MB limit
app.register_blueprint(errors.bp)      # friendly error pages for the whole app


@app.route("/")
def home():
    return render_template("home.html")


if __name__ == "__main__":
    # ssl_context="adhoc" = HTTPS with a self-signed certificate (development only)
    app.run(host="127.0.0.1", port=5001, debug=False, ssl_context="adhoc")
