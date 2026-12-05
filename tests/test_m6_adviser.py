"""Milestone 6: the adviser workflow (queue, assign, replies, internal notes, status)."""
import sqlite3

import db
from app import app as flask_app
from conftest import case_from_amara, login, make_account, post


def test_advisers_cannot_use_student_pages(client):
    make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")
    assert client.get("/cases/new").status_code == 403


def test_adviser_sees_only_their_specialism(client):
    case_id = case_from_amara(client, category="Wellbeing")
    make_account("adviser", "maria", specialism="Wellbeing")
    make_account("adviser", "jamal", specialism="Financial")
    login(client, "adviser", "jamal")
    assert b"Struggling with stress" not in client.get("/adviser").data
    assert client.get(f"/adviser/cases/{case_id}").status_code == 403
    post(client, "/logout")
    login(client, "adviser", "maria")
    assert b"Struggling with stress" in client.get("/adviser").data
    assert client.get(f"/adviser/cases/{case_id}").status_code == 200


def test_adviser_assigns_replies_and_adds_internal_note(client):
    case_id = case_from_amara(client)
    make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")
    post(client, f"/adviser/cases/{case_id}/assign")
    post(client, f"/adviser/cases/{case_id}/note", body="Booked you a wellbeing appointment.")
    post(client, f"/adviser/cases/{case_id}/note", body="Check in again next week.", internal="yes")
    with flask_app.app_context():
        case = db.query("casework", "SELECT * FROM cases WHERE id = ?", (case_id,), one=True)
    assert case["status"] == "In progress"
    post(client, "/logout")
    login(client, "student", "amara")
    page = client.get(f"/cases/{case_id}").data
    assert b"Booked you a wellbeing appointment." in page        # reply: visible
    assert b"Check in again next week." not in page               # internal note: never sent


def test_student_can_reply_on_own_case(client):
    case_id = case_from_amara(client)
    login(client, "student", "amara")
    post(client, f"/cases/{case_id}/reply", body="Thank you, Tuesday works.")
    assert b"Thank you, Tuesday works." in client.get(f"/cases/{case_id}").data


def test_other_adviser_cannot_change_an_assigned_case(client):
    case_id = case_from_amara(client)
    make_account("adviser", "maria", specialism="Wellbeing")
    make_account("adviser", "lena", specialism="Wellbeing")
    login(client, "adviser", "maria")
    post(client, f"/adviser/cases/{case_id}/assign")
    post(client, "/logout")
    login(client, "adviser", "lena")
    assert client.get(f"/adviser/cases/{case_id}").status_code == 403
    response = post(client, f"/adviser/cases/{case_id}/status", status="Closed", priority="Low")
    assert response.status_code == 403


def test_closing_a_case_records_closed_at_and_rejects_bad_status(client):
    case_id = case_from_amara(client)
    make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")
    post(client, f"/adviser/cases/{case_id}/assign")
    assert post(client, f"/adviser/cases/{case_id}/status", status="Deleted", priority="Low").status_code == 400
    post(client, f"/adviser/cases/{case_id}/status", status="Closed", priority="Normal")
    with flask_app.app_context():
        case = db.query("casework", "SELECT * FROM cases WHERE id = ?", (case_id,), one=True)
    assert case["status"] == "Closed" and case["closed_at"]


def test_notes_are_encrypted_in_the_database(client):
    case_id = case_from_amara(client)
    make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")
    post(client, f"/adviser/cases/{case_id}/assign")
    post(client, f"/adviser/cases/{case_id}/note", body="Private wellbeing detail", internal="yes")
    conn = sqlite3.connect(flask_app.config["DATABASES"]["casework"])
    stored = conn.execute("SELECT body FROM case_notes").fetchone()[0]
    conn.close()
    assert "Private wellbeing detail" not in stored


def test_student_cannot_edit_after_an_adviser_takes_the_case(client):
    case_id = case_from_amara(client)
    make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")
    post(client, f"/adviser/cases/{case_id}/assign")
    post(client, "/logout")
    login(client, "student", "amara")
    response = client.get(f"/cases/{case_id}/edit")
    assert response.status_code == 302                      # sent back to the case page


def test_archived_case_leaves_the_adviser_queue(client):
    case_id = case_from_amara(client)
    login(client, "student", "amara")
    post(client, f"/cases/{case_id}/archive")
    post(client, "/logout")
    make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")
    assert b"Struggling with stress" not in client.get("/adviser").data


def test_only_the_first_of_two_advisers_gets_the_case(client, monkeypatch):
    """Race: Lena opened the case while it was free, but Maria's click reached the server first.
    Lena's UPDATE changes nothing, so she must not be told she has it, and no false audit row is written."""
    import adviser
    case_id = case_from_amara(client)
    make_account("adviser", "maria", specialism="Wellbeing")
    make_account("adviser", "lena", specialism="Wellbeing")
    login(client, "adviser", "maria")
    post(client, f"/adviser/cases/{case_id}/assign")
    post(client, "/logout")
    login(client, "adviser", "lena")
    with flask_app.app_context():
        stale = dict(db.query("casework", "SELECT * FROM cases WHERE id = ?", (case_id,), one=True))
    stale["adviser_id"] = None                                  # what Lena saw a moment earlier
    monkeypatch.setattr(adviser, "adviser_case_or_403", lambda *args, **kwargs: stale)
    response = post(client, f"/adviser/cases/{case_id}/assign")
    assert response.headers["Location"].endswith("/adviser")    # back to the queue, not the case
    with flask_app.app_context():
        case = db.query("casework", "SELECT adviser_id FROM cases WHERE id = ?", (case_id,), one=True)
        assigned = db.query("casework", "SELECT COUNT(*) AS n FROM audit_log WHERE action = 'case_assigned'",
                            one=True)
        maria = db.query("advisers", "SELECT id FROM advisers WHERE username = 'maria'", one=True)
    assert case["adviser_id"] == maria["id"]                    # Maria keeps it
    assert assigned["n"] == 1                                   # only Maria's assignment is audited
