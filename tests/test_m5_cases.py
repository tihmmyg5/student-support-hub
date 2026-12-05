"""Milestone 5: students' requests - create, read, update, archive (CRUD), encrypted."""
import sqlite3

import db
from app import app as flask_app
from conftest import login, make_account, post, submit_case


def test_student_submits_and_sees_own_case(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    case_id = submit_case(client)
    page = client.get(f"/cases/{case_id}").data
    assert b"I was ill for two weeks" in page
    assert b"Extension for COM7033" in client.get("/cases").data


def test_description_is_encrypted_in_the_database(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    submit_case(client)
    conn = sqlite3.connect(flask_app.config["DATABASES"]["casework"])
    stored = conn.execute("SELECT description FROM cases").fetchone()[0]
    conn.close()
    assert "ill for two weeks" not in stored
    assert stored.startswith("gAAAA")                      # what Fernet tokens look like


def test_student_cannot_open_another_students_case(client):
    make_account("student", "amara")
    make_account("student", "ben")
    login(client, "student", "amara")
    case_id = submit_case(client)
    post(client, "/logout")
    login(client, "student", "ben")
    assert client.get(f"/cases/{case_id}").status_code == 403
    assert b"Extension for COM7033" not in client.get("/cases").data


def test_case_rejects_unknown_category_and_short_text(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    response = post(client, "/cases/new", category="Parking", title="Hi", description="short")
    assert b"Choose a category" in response.data and b"Title: 5-120" in response.data
    with flask_app.app_context():
        assert db.query("casework", "SELECT * FROM cases") == []


def test_student_edits_own_open_case(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    case_id = submit_case(client)
    post(client, f"/cases/{case_id}/edit", category="Academic", title="Extension for COM7033 (updated)",
         description="I was ill for three weeks and need an extension on my coursework.")
    page = client.get(f"/cases/{case_id}").data
    assert b"(updated)" in page and b"three weeks" in page


def test_student_cannot_edit_or_archive_another_students_case(client):
    make_account("student", "amara")
    make_account("student", "ben")
    login(client, "student", "amara")
    case_id = submit_case(client)
    post(client, "/logout")
    login(client, "student", "ben")
    assert client.get(f"/cases/{case_id}/edit").status_code == 403
    assert post(client, f"/cases/{case_id}/archive").status_code == 403


def test_archive_is_a_soft_delete(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    case_id = submit_case(client)
    post(client, f"/cases/{case_id}/archive")
    assert b"Extension for COM7033" not in client.get("/cases").data          # gone from the list
    assert b"Extension for COM7033" in client.get("/cases?archived=1").data   # but still kept
    with flask_app.app_context():
        case = db.query("casework", "SELECT archived, status FROM cases WHERE id = ?", (case_id,), one=True)
    assert case["archived"] == 1 and case["status"] == "Closed"


def test_withdraw_asks_for_confirmation_without_weakening_the_csp(client):
    """Usability: withdrawing a request cannot be undone by the student, so the button asks
    "Are you sure?" first. The question comes from a CSP-allowed file, never inline script,
    and the server still enforces ownership whatever the browser does."""
    make_account("student", "amara")
    login(client, "student", "amara")
    case_id = submit_case(client)
    page = client.get(f"/cases/{case_id}").get_data(as_text=True)
    assert 'data-confirm="Withdraw this request?' in page
    assert '<script src="/static/confirm.js" defer></script>' in page
    script = client.get("/static/confirm.js")
    assert script.status_code == 200 and "window.confirm" in script.get_data(as_text=True)
    assert "unsafe-inline" not in client.get("/").headers["Content-Security-Policy"]
