"""
conftest.py - shared test set-up. pytest loads this file automatically.
Every test gets a fresh set of throwaway database files, never the real ones.
Run all tests with:  python -m pytest -v
"""
import re

import mongomock
import pyotp
import pytest

import auth
import db
from app import app as flask_app
from extensions import limiter

STRONG = "Correct-Horse-42"   # passes the password policy


@pytest.fixture
def client(tmp_path):
    # Test mode: crashes show the real Python error to pytest (for me to fix),
    # instead of the polite error page real users see
    flask_app.config.update(
        TESTING=True,
        # Tests use throwaway databases, never the development or production files
        DATABASES={name: str(tmp_path / f"{name}.db")
                   for name in ("students", "advisers", "admins", "casework")},
        AUDIT_KEY_FILE=str(tmp_path / "audit.key"),
        FERNET_KEY_FILE=str(tmp_path / "secret.key"),
    )
    # A fake, in-memory MongoDB (mongomock): tests never touch Atlas or need its password
    flask_app.extensions["mongo_client"] = mongomock.MongoClient()
    with flask_app.app_context():
        db.init_db()                       # build the tables in the throwaway files
    limiter.reset()                        # each test starts with a clean rate-limit count

    # builds a browser simulation to test the Flask application and takes care of cleanup automatically.
    with flask_app.test_client() as test_client:
        test_client.environ_base["HTTP_X_FORWARDED_PROTO"] = "https"   # look like HTTPS (Talisman)
        yield test_client


def make_account(role, username, specialism=None, password=STRONG):
    """Create an account straight in that role's database (for tests)."""
    with flask_app.app_context():
        return auth.create_account(role, username, f"Test {username.title()}",
                                   f"{username}@example.ac.uk", password, specialism)


def token(client):
    """Read a real CSRF token from a form, exactly as a browser would (Flask-WTF signs it)."""
    page = client.get("/login").get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)


def post(client, url, **data):
    """POST a form the way the browser does: with the CSRF token."""
    return client.post(url, data={"csrf_token": token(client), **data})


def login(client, role, username, password=STRONG):
    response = post(client, "/login", role=role, username=username, password=password)
    if role == "admin" and response.status_code == 302:
        complete_manager_mfa(client, username, response)
    return response


MFA_SECRETS = {}   # admin username -> authenticator secret, so later logins can type the code


def complete_manager_mfa(client, username, response):
    """The service manager must use 2-step login (SR20): set it up at the first login,
    then type the 6-digit code at every later login, as the real manager would."""
    if response.headers["Location"].endswith("/login/mfa"):
        post(client, "/login/mfa", code=pyotp.TOTP(MFA_SECRETS[username]).now())
        return
    client.get("/account/mfa")
    with client.session_transaction() as test_session:
        MFA_SECRETS[username] = test_session["mfa_new_secret"]
    post(client, "/account/mfa", code=pyotp.TOTP(MFA_SECRETS[username]).now())


def submit_case(client, title="Extension for COM7033", category="Academic",
                description="I was ill for two weeks and need an extension on my coursework."):
    response = post(client, "/cases/new", category=category, title=title, description=description)
    return int(response.headers["Location"].rsplit("/", 1)[1]) if response.status_code == 302 else None


def case_from_amara(client, category="Wellbeing"):
    """Amara submits a case, then logs out. Returns the case id."""
    make_account("student", "amara")
    login(client, "student", "amara")
    case_id = submit_case(client, title="Struggling with stress", category=category)
    post(client, "/logout")
    return case_id


def create_adviser_by_admin(client, username="maria", specialism="Wellbeing"):
    """The logged-in service manager creates an adviser; returns the generated temporary password,
    read from the page exactly as the manager would see it."""
    page = post(client, "/admin/users", username=username, full_name=f"Test {username.title()}",
                email=f"{username}@example.ac.uk", specialism=specialism).get_data(as_text=True)
    return re.search(r'id="temporary-password">([^<]+)<', page).group(1)


def audit_actions():
    with flask_app.app_context():
        return [row["action"] for row in db.query("casework", "SELECT action FROM audit_log ORDER BY id")]
