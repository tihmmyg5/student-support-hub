"""Milestone 7: the service manager (adviser accounts, audit log, statistics, retention, resources)."""
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

import db
import mongo
from app import app as flask_app
from conftest import (STRONG, audit_actions, case_from_amara, create_adviser_by_admin, login, make_account,
                      post, submit_case)


def test_actions_are_written_to_the_audit_log(client):
    post(client, "/register", username="amara", full_name="Amara Obi",
         email="amara@example.ac.uk", password=STRONG)
    login(client, "student", "amara")
    case_id = submit_case(client)
    post(client, "/logout")
    login(client, "student", "amara", "Wrong-Password-1")
    login(client, "student", "amara")
    client.get(f"/cases/{case_id}")
    actions = audit_actions()
    for expected in ("register", "login", "case_created", "logout", "login_failed", "case_viewed"):
        assert expected in actions


def test_audit_log_cannot_be_edited_or_deleted(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    conn = sqlite3.connect(flask_app.config["DATABASES"]["casework"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE audit_log SET action = 'nothing happened'")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM audit_log")
    conn.close()


def test_tampering_is_detected(client):
    make_account("admin", "grace")
    login(client, "admin", "grace")
    assert b"Hash chain verified" in client.get("/admin/audit").data
    # An attacker with file access drops the trigger and rewrites history
    conn = sqlite3.connect(flask_app.config["DATABASES"]["casework"])
    conn.execute("DROP TRIGGER audit_no_update")
    conn.execute("UPDATE audit_log SET target = 'someone else' WHERE id = 1")
    conn.commit()
    conn.close()
    assert b"Tampering detected at row 1" in client.get("/admin/audit").data


def test_admin_creates_adviser_who_can_log_in(client):
    make_account("admin", "grace")
    login(client, "admin", "grace")
    temporary = create_adviser_by_admin(client, "maria")
    assert len(temporary) == 16                               # generated, not chosen by the manager
    post(client, "/logout")
    assert login(client, "adviser", "maria", temporary).status_code == 302


def test_new_adviser_must_replace_the_temporary_password(client):
    make_account("admin", "grace")
    login(client, "admin", "grace")
    temporary = create_adviser_by_admin(client, "maria")
    post(client, "/logout")
    login(client, "adviser", "maria", temporary)
    response = client.get("/adviser")
    assert response.status_code == 302 and response.headers["Location"].endswith("/account/password")
    post(client, "/account/password", current_password=temporary, new_password="Seaside-Lamp-2026")
    assert client.get("/adviser").status_code == 200          # her own password: full access


def test_admin_never_sees_password_hashes(client):
    make_account("student", "amara")
    make_account("admin", "grace")
    login(client, "admin", "grace")
    page = client.get("/admin/users").data
    assert b"amara" in page
    assert b"$argon2id$" not in page


def test_deactivated_adviser_is_logged_out_immediately(client):
    make_account("admin", "grace")
    adviser_id = make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")
    assert client.get("/adviser").status_code == 200
    with flask_app.app_context():
        db.execute("advisers", "UPDATE advisers SET active = 0 WHERE id = ?", (adviser_id,))
    assert client.get("/adviser").status_code == 302          # session no longer trusted


def test_admin_overview_shows_no_case_text(client):
    case_from_amara(client)
    make_account("admin", "grace")
    login(client, "admin", "grace")
    page = client.get("/admin").data
    assert b"Struggling with stress" not in page and b"ill for two weeks" not in page


def test_statistics_hide_small_numbers(client):
    with flask_app.app_context():
        for n in range(4):
            db.execute("casework", "INSERT INTO cases (student_id, category, title, description, created_at) "
                       "VALUES (?, ?, ?, ?, ?)", (1, "Academic", f"Case {n}", "x", db.now()))
        db.execute("casework", "INSERT INTO cases (student_id, category, title, description, created_at) "
                   "VALUES (?, ?, ?, ?, ?)", (1, "Disability", "Rare case", "x", db.now()))
    make_account("admin", "grace")
    login(client, "admin", "grace")
    page = client.get("/admin/stats").data
    assert b"<td>4</td>" in page            # 4 Academic cases: shown
    assert b"&lt;3" in page                 # 1 Disability case: hidden


def test_admin_edits_an_adviser(client):
    make_account("admin", "grace")
    adviser_id = make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "admin", "grace")
    post(client, f"/admin/advisers/{adviser_id}/edit", full_name="Maria Smith-Jones", specialism="Financial")
    with flask_app.app_context():
        row = db.query("advisers", "SELECT full_name, specialism FROM advisers WHERE id = ?", (adviser_id,), one=True)
    assert row["full_name"] == "Maria Smith-Jones" and row["specialism"] == "Financial"


def test_purge_removes_only_old_closed_cases(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    old_id = submit_case(client, title="Old closed case")
    new_id = submit_case(client, title="Recent open case")
    long_ago = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat(timespec="seconds")
    with flask_app.app_context():
        db.execute("casework", "UPDATE cases SET status = 'Closed', closed_at = ? WHERE id = ?", (long_ago, old_id))
    result = flask_app.test_cli_runner().invoke(args=["purge-closed", "--days", "365"])
    assert "Deleted 1" in result.output
    with flask_app.app_context():
        remaining = [row["id"] for row in db.query("casework", "SELECT id FROM cases")]
    assert remaining == [new_id]


def test_unused_temporary_password_expires_after_24_hours(client):
    make_account("admin", "grace")
    login(client, "admin", "grace")
    temporary = create_adviser_by_admin(client, "maria")
    post(client, "/logout")
    two_days_ago = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat(timespec="seconds")
    with flask_app.app_context():
        db.execute("advisers", "UPDATE advisers SET temp_password_set_at = ? WHERE username = ?",
                   (two_days_ago, "maria"))
    response = login(client, "adviser", "maria", temporary)
    assert response.status_code == 401 and b"temporary password has expired" in response.data
    assert b'value="adviser" selected' in response.data          # the form remembers "Adviser"
    login(client, "admin", "grace")                     # the manager issues a fresh one
    with flask_app.app_context():
        adviser_id = db.query("advisers", "SELECT id FROM advisers WHERE username = ?", ("maria",), one=True)["id"]
    page = post(client, f"/admin/advisers/{adviser_id}/reset-password").get_data(as_text=True)
    fresh = re.search(r'id="temporary-password">([^<]+)<', page).group(1)
    assert fresh != temporary
    post(client, "/logout")
    assert login(client, "adviser", "maria", fresh).status_code == 302


def test_temporary_password_is_shown_once_and_never_in_the_cookie(client):
    make_account("admin", "grace")
    login(client, "admin", "grace")
    temporary = create_adviser_by_admin(client, "maria")
    with client.session_transaction() as test_session:
        assert temporary not in str(dict(test_session))          # not flashed into the session cookie
    assert temporary.encode() not in client.get("/admin/users").data   # never shown again


def test_resources_page_is_public_and_filters_by_category(client):
    flask_app.test_cli_runner().invoke(args=["seed-resources"])
    page = client.get("/resources")                                 # no login needed
    assert page.status_code == 200 and b"Student finance" in page.data
    wellbeing = client.get("/resources?category=Wellbeing").get_data(as_text=True)
    assert "NHS mental health services" in wellbeing and "Student finance" not in wellbeing


def test_only_the_manager_can_change_resources(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    assert post(client, "/admin/resources", title="Fake", category="Academic",
                summary="x", link="https://example.com").status_code in (302, 403)
    post(client, "/logout")
    make_account("admin", "grace")
    login(client, "admin", "grace")
    post(client, "/admin/resources", title="Library opening hours", category="Academic",
         summary="When the library is open.", link="https://example.com/library")
    added = [r for r in mongo_titles() if r["title"] == "Library opening hours"]
    assert len(added) == 1 and "resource_added" in audit_actions()
    assert all(r["title"] != "Fake" for r in mongo_titles())
    post(client, f"/admin/resources/{added[0]['id']}/delete")
    assert "resource_deleted" in audit_actions()
    assert "Library opening hours" not in [r["title"] for r in mongo_titles()]


def mongo_titles():
    """The resources now stored in (fake) MongoDB."""
    with flask_app.app_context():
        return mongo.list_resources()


def test_rebuilt_audit_chain_is_caught_by_the_offsite_copy(client):
    """Security test: an attacker with file access drops the triggers, edits a row and
    recalculates every hash. The SQLite chain then looks valid, but MongoDB disagrees."""
    import audit
    case_from_amara(client)
    path = flask_app.config["DATABASES"]["casework"]
    conn = sqlite3.connect(path)
    conn.executescript("DROP TRIGGER audit_no_update; DROP TRIGGER audit_no_delete;")
    conn.execute("UPDATE audit_log SET action = 'nothing_happened' WHERE id = 1")
    prev = audit.GENESIS
    for r in conn.execute("SELECT id, timestamp, actor_role, actor_id, action, target FROM audit_log ORDER BY id").fetchall():
        new = audit._row_hash(prev, *r[1:])
        conn.execute("UPDATE audit_log SET prev_hash = ?, hash = ? WHERE id = ?", (prev, new, r[0]))
        prev = new
    conn.commit()
    conn.close()
    with flask_app.app_context():
        assert audit.verify_chain() == (True, None)                     # the local chain was rebuilt...
        assert audit.verify_offsite() == ("mismatch", 1)                # ...but Atlas still has the truth


def test_app_keeps_working_when_mongodb_is_down(client):
    """Reliability test with unittest.mock: MongoDB times out, yet login still works, the
    event is still written to SQLite, and the Help page explains instead of crashing."""
    from unittest import mock
    from pymongo.errors import ServerSelectionTimeoutError
    make_account("student", "amara")
    with mock.patch("mongo.get_mongo", side_effect=ServerSelectionTimeoutError("Atlas unreachable")):
        assert login(client, "student", "amara").status_code == 302
        assert "login" in audit_actions()
        page = client.get("/resources")
    assert page.status_code == 200 and b"Resources are unavailable right now" in page.data


def test_manager_is_asked_to_confirm_remove_and_deactivate(client):
    """Usability (SR22): the same CSP-safe confirm.js question as the student's Withdraw button."""
    make_account("admin", "grace")
    login(client, "admin", "grace")
    create_adviser_by_admin(client, "maria")
    users_page = client.get("/admin/users").get_data(as_text=True)
    assert 'data-confirm="Deactivate this adviser?' in users_page
    post(client, "/admin/resources", title="Library opening hours", category="Academic",
         summary="When the library is open.", link="https://example.com/library")
    resources_page = client.get("/admin/resources").get_data(as_text=True)
    assert 'data-confirm="Remove this resource?' in resources_page
