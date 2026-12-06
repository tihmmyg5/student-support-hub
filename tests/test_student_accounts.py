"""Service manager: deactivate and reactivate student accounts, and the one-page overview."""
import db
from app import app as flask_app
from conftest import audit_actions, case_from_amara, login, make_account, post


def student_id(username):
    with flask_app.app_context():
        return db.query("students", "SELECT id FROM students WHERE username = ?", (username,), one=True)["id"]


def test_manager_deactivates_and_reactivates_a_student(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    assert client.get("/cases").status_code == 200
    post(client, "/logout")
    make_account("admin", "grace")
    login(client, "admin", "grace")
    page = client.get("/admin/users").get_data(as_text=True)
    assert 'data-confirm="Deactivate this student?' in page              # "Are you sure?" first
    post(client, f"/admin/students/{student_id('amara')}/toggle")
    assert "student_deactivated" in audit_actions()                       # SR10
    post(client, "/logout")
    refused = login(client, "student", "amara")
    assert refused.status_code == 401
    assert b"Incorrect username, password or role." in refused.data       # same message as any failure
    login(client, "admin", "grace")
    post(client, f"/admin/students/{student_id('amara')}/toggle")
    assert "student_activated" in audit_actions()
    post(client, "/logout")
    assert login(client, "student", "amara").status_code == 302


def test_deactivated_student_is_logged_out_immediately(client):
    make_account("student", "amara")
    login(client, "student", "amara")
    assert client.get("/cases").status_code == 200
    with flask_app.app_context():
        db.execute("students", "UPDATE students SET active = 0 WHERE username = ?", ("amara",))
    assert client.get("/cases").status_code == 302                        # session no longer trusted


def test_only_the_manager_can_deactivate_a_student(client):
    make_account("student", "amara")
    make_account("student", "ben")
    login(client, "student", "ben")
    assert post(client, f"/admin/students/{student_id('amara')}/toggle").status_code == 403
    with flask_app.app_context():
        row = db.query("students", "SELECT active FROM students WHERE username = 'amara'", one=True)
    assert row["active"] == 1


def test_older_database_gets_the_active_column(client):
    """init-db upgrades a students.db made before this change; existing students stay active."""
    with flask_app.app_context():
        conn = db.get_db("students")
        conn.execute("DROP TABLE students")
        conn.execute("CREATE TABLE students (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, "
                     "full_name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, "
                     "failed_logins INTEGER NOT NULL DEFAULT 0, locked_until TEXT, created_at TEXT NOT NULL)")
        conn.execute("INSERT INTO students (username, full_name, email, password_hash, created_at) "
                     "VALUES ('old', 'Old Student', 'old@example.ac.uk', 'x', '2026-11-01T10:00:00+00:00')")
        conn.commit()
        db.init_db()
        db.init_db()                                                    # safe to run twice
        row = db.query("students", "SELECT active FROM students WHERE username = 'old'", one=True)
    assert row["active"] == 1


def test_manager_dashboard_is_one_page_overview(client):
    case_from_amara(client)
    make_account("admin", "grace")
    login(client, "admin", "grace")
    response = client.get("/dashboard")
    assert response.status_code == 302 and response.headers["Location"].endswith("/admin")
    page = client.get("/admin").get_data(as_text=True)
    for heading in ("Cases", "People", "Security", "Recent activity", "Cases by category"):
        assert heading in page
    assert "Waiting for an adviser" in page and "Failed logins, last 24 hours" in page
    assert "Struggling with stress" not in page                          # never the text of a case
    with flask_app.app_context():
        db.execute("casework", "UPDATE cases SET archived = 1")           # the student withdraws it
    page = client.get("/admin").get_data(as_text=True)
    assert "No cases yet." in page                                        # withdrawn: not in the category table


def test_temporary_password_has_a_copy_button_without_weakening_the_csp(client):
    make_account("admin", "grace")
    login(client, "admin", "grace")
    page = post(client, "/admin/users", username="maria", full_name="Test Maria",
                email="maria@example.ac.uk", specialism="Wellbeing").get_data(as_text=True)
    assert 'data-copy-target="temporary-password"' in page and "/static/copy.js" in page
    script = client.get("/static/copy.js")
    assert script.status_code == 200 and b"navigator.clipboard" in script.data
    assert "unsafe-inline" not in client.get("/").headers["Content-Security-Policy"]


def test_student_dashboard_shows_only_their_own_requests(client):
    case_from_amara(client)                                               # Amara's "Struggling with stress"
    make_account("student", "ben")
    login(client, "student", "ben")
    page = client.get("/dashboard").get_data(as_text=True)
    assert "Waiting for an adviser" in page and "New request" in page
    assert "Struggling with stress" not in page                          # never another student's request
    post(client, "/logout")
    login(client, "student", "amara")
    page = client.get("/dashboard").get_data(as_text=True)
    assert "Struggling with stress" in page                              # their own, most recent first


def test_adviser_dashboard_shows_queue_and_own_cases(client):
    case_id = case_from_amara(client, category="Wellbeing")
    make_account("adviser", "jamal", specialism="Financial")
    login(client, "adviser", "jamal")
    page = client.get("/dashboard").get_data(as_text=True)
    assert "Struggling with stress" not in page                          # other specialism: not shown
    post(client, "/logout")
    make_account("adviser", "maria", specialism="Wellbeing")
    login(client, "adviser", "maria")
    post(client, f"/adviser/cases/{case_id}/assign")
    page = client.get("/dashboard").get_data(as_text=True)
    assert "Your open cases" in page and "Struggling with stress" in page


def test_accounts_pages_do_not_name_the_databases(client):
    """Information disclosure: storage details are not shown on screen (SR11)."""
    make_account("admin", "grace")
    login(client, "admin", "grace")
    pages = client.get("/admin/users").get_data(as_text=True) + client.get("/admin/resources").get_data(as_text=True)
    assert ".db" not in pages and "MongoDB" not in pages
    assert pages.index("Add an adviser") < pages.index("<h2>Advisers</h2>") < pages.index("<h2>Students</h2>")
