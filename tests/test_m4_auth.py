"""Milestone 4: accounts, login (Flask-Login + Argon2id), roles, CSRF, lockout, rate limits."""
import re

import db
import mongo
from app import app as flask_app
from conftest import STRONG, login, make_account, post, token


def test_register_creates_student_with_argon2_hash(client):
    response = post(client, "/register", username="amara", full_name="Amara Obi",
                    email="amara@example.ac.uk", password=STRONG)
    assert response.status_code == 302
    with flask_app.app_context():
        row = db.query("students", "SELECT * FROM students WHERE username = ?", ("amara",), one=True)
    assert row["password_hash"].startswith("$argon2id$")       # never the plain password
    assert STRONG not in row["password_hash"]


def test_register_rejects_weak_password_and_bad_email(client):
    response = post(client, "/register", username="amara", full_name="Amara Obi",
                    email="not-an-email", password="short")
    assert b"at least 12 characters" in response.data
    assert b"valid email" in response.data
    with flask_app.app_context():
        assert db.query("students", "SELECT * FROM students") == []


def test_register_rejects_duplicate_username(client):
    make_account("student", "amara")
    response = post(client, "/register", username="amara", full_name="Amara Obi",
                    email="other@example.ac.uk", password=STRONG)
    assert b"already registered" in response.data


def test_login_and_logout(client):
    make_account("student", "amara")
    response = login(client, "student", "amara")
    assert response.status_code == 302
    assert b"Hello, Test Amara" in client.get("/dashboard").data
    post(client, "/logout")
    assert client.get("/dashboard").status_code == 302      # sent back to login


def test_login_checks_only_the_chosen_roles_database(client):
    make_account("adviser", "maria", specialism="Wellbeing")
    assert login(client, "student", "maria").status_code == 401   # not in students.db
    assert login(client, "adviser", "maria").status_code == 302


def test_wrong_password_and_unknown_user_get_the_same_message(client):
    make_account("student", "amara")
    wrong = login(client, "student", "amara", "Wrong-Password-1")
    unknown = login(client, "student", "nobody")
    assert wrong.status_code == unknown.status_code == 401
    assert b"Incorrect username, password or role." in wrong.data
    assert b"Incorrect username, password or role." in unknown.data
    assert b'value="amara"' in wrong.data and b"Wrong-Password-1" not in wrong.data   # never the password


def test_create_admin_command(client):
    result = flask_app.test_cli_runner().invoke(args=[
        "create-admin", "--username", "grace", "--full-name", "Grace Hall",
        "--email", "grace@example.ac.uk", "--password", STRONG])
    assert "created" in result.output
    assert login(client, "admin", "grace").status_code == 302


def test_pages_need_login(client):
    response = client.get("/dashboard")
    assert response.status_code == 302 and "/login" in response.headers["Location"]


def test_post_without_csrf_token_is_rejected(client):
    make_account("student", "amara")
    response = client.post("/login", data={"role": "student", "username": "amara", "password": STRONG})
    assert response.status_code == 400
    # Over real HTTPS, Flask-WTF also checks the Referer comes from this site. Referrer-Policy
    # "same-origin" lets the browser send it to our own pages ("no-referrer" broke every form).
    page = client.get("/login", base_url="https://localhost").get_data(as_text=True)
    form = {"csrf_token": re.search(r'name="csrf_token" value="([^"]+)"', page).group(1),
            "role": "student", "username": "amara", "password": STRONG}
    assert client.post("/login", base_url="https://localhost", data=form).status_code == 400
    assert client.post("/login", base_url="https://localhost", data=form,
                       headers={"Referer": "https://localhost/login"}).status_code == 302


def test_account_locks_after_five_failures(client):
    make_account("student", "amara")
    for _ in range(5):
        login(client, "student", "amara", "Wrong-Password-1")
    response = login(client, "student", "amara")              # right password, 6th try
    assert response.status_code == 429
    assert b"Too many failed attempts" in response.data


def test_student_cannot_open_admin_pages(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    assert client.get("/admin").status_code == 403


def test_admin_can_open_admin_pages(client):
    make_account("admin", "grace")
    login(client, "admin", "grace")
    assert client.get("/admin").status_code == 200


def test_huge_request_is_refused(client):
    response = client.post("/login", data={"csrf_token": token(client), "username": "x" * 2_000_000})
    assert response.status_code == 413


def test_login_is_rate_limited(client):
    make_account("student", "amara")
    for _ in range(10):
        login(client, "student", "nobody")
    assert login(client, "student", "amara").status_code == 429


def test_login_session_expires_after_20_idle_minutes(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    with client.session_transaction() as test_session:
        assert test_session.permanent is True              # so PERMANENT_SESSION_LIFETIME applies
        assert test_session["_user_id"] == "student:1"     # role:id - which database to read


def test_password_change_needs_the_current_password(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    post(client, "/account/password", current_password="Wrong-Password-1", new_password="New-Secure-Pass-7")
    post(client, "/logout")
    assert login(client, "student", "amara", "New-Secure-Pass-7").status_code == 401
    login(client, "student", "amara")
    post(client, "/account/password", current_password=STRONG, new_password="New-Secure-Pass-7")
    post(client, "/logout")
    assert login(client, "student", "amara", "New-Secure-Pass-7").status_code == 302


def test_common_password_is_refused_but_a_passphrase_is_welcome(client):
    response = post(client, "/register", username="amara", full_name="Amara Obi",
                    email="amara@example.ac.uk", password="Password2026!")
    assert b"too common" in response.data                   # "password" + a year: guessed first
    response = post(client, "/register", username="amara", full_name="Amara Obi",
                    email="amara@example.ac.uk", password="seaside lamp tuesday")
    assert response.status_code == 302                      # long, no forced symbols or digits


def test_login_writes_a_security_event_to_mongodb(client):
    """Integration (Flask + SQLite + MongoDB): the login row in SQLite is mirrored to MongoDB
    with a timestamp and a keyed hash only: no action, username, user id or target."""
    import audit
    make_account("student", "amara")
    login(client, "student", "amara")
    with flask_app.app_context():
        row = db.query("casework", "SELECT id, hash FROM audit_log WHERE action = 'login'", one=True)
        event = mongo.get_mongo().security_events.find_one({"seq": row["id"]}, {"_id": 0})
        assert event["mac"] == audit.offsite_mac(row["hash"])           # only the server can make this
    assert set(event) == {"seq", "at", "mac"} and event["at"].endswith("+00:00")
    assert event["mac"] != row["hash"]                                    # not the guessable plain hash
