"""Milestone 8: 2-step login (required for the manager, optional for advisers), and the whole journey."""
import pyotp

import db
from app import app as flask_app
from conftest import STRONG, audit_actions, create_adviser_by_admin, login, make_account, post, submit_case


def test_adviser_with_mfa_needs_a_code(client):
    make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")
    client.get("/account/mfa")
    with client.session_transaction() as test_session:
        secret = test_session["mfa_new_secret"]
    post(client, "/account/mfa", code=pyotp.TOTP(secret).now())
    post(client, "/logout")
    response = login(client, "adviser", "maria")
    assert response.headers["Location"].endswith("/login/mfa")      # password alone is not enough
    assert client.get("/adviser").status_code == 302
    post(client, "/login/mfa", code="000000")
    assert client.get("/adviser").status_code == 302
    post(client, "/login/mfa", code=pyotp.TOTP(secret).now())
    assert client.get("/adviser").status_code == 200
    post(client, "/logout")
    login(client, "adviser", "maria")
    for _ in range(9):                                               # with the 2 codes above: past 10 a minute
        post(client, "/login/mfa", code="000000")
    assert post(client, "/login/mfa", code=pyotp.TOTP(secret).now()).status_code == 429   # guessing is slowed


def test_service_manager_must_set_up_two_step_login(client):
    make_account("admin", "grace")
    post(client, "/login", role="admin", username="grace", password=STRONG)   # password only
    blocked = client.get("/admin/users")
    assert blocked.status_code == 302 and blocked.headers["Location"].endswith("/account/mfa")
    setup_page = client.get("/account/mfa")
    assert b'src="data:image/svg+xml' in setup_page.data          # QR code drawn on the server, no outside service
    assert b"unsafe-inline" not in setup_page.headers["Content-Security-Policy"].encode()
    assert b'data-copy-target="setup-key"' in setup_page.data and b"otpauth://" not in setup_page.data   # key + copy, no raw link
    with client.session_transaction() as test_session:
        secret = test_session["mfa_new_secret"]
    post(client, "/account/mfa", code=pyotp.TOTP(secret).now())
    assert client.get("/admin/users").status_code == 200                       # now allowed in
    post(client, "/logout")
    again = post(client, "/login", role="admin", username="grace", password=STRONG)
    assert again.headers["Location"].endswith("/login/mfa")                    # code needed every time


def test_mfa_secret_is_encrypted(client):
    make_account("admin", "grace")
    login(client, "admin", "grace")
    client.get("/account/mfa")
    with client.session_transaction() as test_session:
        secret = test_session["mfa_new_secret"]
    post(client, "/account/mfa", code=pyotp.TOTP(secret).now())
    with flask_app.app_context():
        stored = db.query("admins", "SELECT totp_secret FROM admins", one=True)["totp_secret"]
    assert secret not in stored


def test_end_to_end_support_journey(client):
    """The demo story in one test: every role, every boundary."""
    make_account("admin", "grace")
    login(client, "admin", "grace")
    temporary = create_adviser_by_admin(client, "maria", specialism="Financial")
    post(client, "/logout")
    post(client, "/register", username="amara", full_name="Amara Obi",
         email="amara@example.ac.uk", password=STRONG)
    login(client, "student", "amara")
    case_id = submit_case(client, title="Hardship fund", category="Financial",
                          description="My bursary payment is late and I cannot pay rent this month.")
    post(client, "/logout")
    login(client, "adviser", "maria", temporary)
    post(client, "/account/password", current_password=temporary, new_password="Seaside-Lamp-2026")
    post(client, f"/adviser/cases/{case_id}/assign")
    post(client, f"/adviser/cases/{case_id}/note", body="You qualify for the hardship fund. Form attached.")
    post(client, f"/adviser/cases/{case_id}/note", body="Fast-track: rent due Friday.", internal="yes")
    post(client, f"/adviser/cases/{case_id}/status", status="Closed", priority="High")
    post(client, "/logout")
    login(client, "student", "amara")
    page = client.get(f"/cases/{case_id}").data
    assert b"You qualify for the hardship fund" in page and b"Fast-track" not in page
    assert b"Closed" in page
    post(client, "/logout")
    login(client, "admin", "grace")
    assert b"Hash chain verified" in client.get("/admin/audit").data


def test_every_form_field_has_a_label():
    """Usability / accessibility (WCAG 1.3.1): every visible input, select and textarea in
    every template sits inside a <label>, so screen readers can name it."""
    from html.parser import HTMLParser
    import os

    class FieldChecker(HTMLParser):
        def __init__(self):
            super().__init__()
            self.depth, self.unlabelled = 0, []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "label":
                self.depth += 1
            elif tag in ("input", "select", "textarea") and attrs.get("type") not in ("hidden", "submit"):
                if self.depth == 0:
                    self.unlabelled.append(attrs.get("name"))

        def handle_endtag(self, tag):
            if tag == "label":
                self.depth -= 1

    folder = os.path.join(flask_app.root_path, "templates")
    for name in os.listdir(folder):
        checker = FieldChecker()
        checker.feed(open(os.path.join(folder, name), encoding="utf-8").read())
        assert checker.unlabelled == [], f"{name}: fields without a label: {checker.unlabelled}"


def test_after_logout_protected_pages_send_you_to_login(client):
    """System test (session security): logout clears the session, and going back to a
    protected page redirects to the login page instead of showing old data. Logging in as
    someone else ends the first session and records it."""
    make_account("student", "amara")
    login(client, "student", "amara")
    case_id = submit_case(client)
    post(client, "/logout")
    for page in ("/dashboard", "/cases", f"/cases/{case_id}"):
        response = client.get(page)
        assert response.status_code == 302 and "/login" in response.headers["Location"]
    login(client, "student", "amara")
    make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")                           # logs in as someone else without logging out
    assert audit_actions()[-2:] == ["logout", "login"]          # the student's session ended and was recorded
    assert client.get(f"/cases/{case_id}").status_code == 403   # nothing of the student's session is left
    make_account("admin", "grace")
    login(client, "admin", "grace")                             # first login: sets up 2-step login
    post(client, "/logout")
    login(client, "student", "amara")
    login(client, "admin", "grace")                             # password, then the 6-digit code
    assert audit_actions()[-2:] == ["logout", "login"]          # same on the 2-step path

