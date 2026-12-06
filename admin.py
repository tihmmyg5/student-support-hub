"""
admin.py - the service manager: adviser accounts (CRUD), statistics and the audit log.
Separation of duties: the admin manages ACCOUNTS and sees COUNTS, but never reads the text
of a case and never sees a password hash.
"""
from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

import audit
import auth
import db
import stats
from cases import CATEGORIES
from security import role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


def get_adviser(adviser_id):
    # Deliberately NOT selecting password_hash: the admin never needs it
    adviser = db.query("advisers", "SELECT id, username, full_name, email, specialism, active, created_at "
                       "FROM advisers WHERE id = ?", (adviser_id,), one=True)
    if adviser is None:
        abort(404)
    return adviser


@bp.route("")
@role_required("admin")
def home():
    """The manager's single pane of glass. Metadata only: counts, account states and audit
    events, never the text of a case or a password hash."""
    counts = db.query("casework", "SELECT status, COUNT(*) AS total FROM cases WHERE archived = 0 "
                      "GROUP BY status")
    archived = db.query("casework", "SELECT COUNT(*) AS total FROM cases WHERE archived = 1", one=True)
    waiting = db.query("casework", "SELECT COUNT(*) AS total FROM cases WHERE adviser_id IS NULL "
                       "AND status != 'Closed' AND archived = 0", one=True)
    people = {
        "students": db.query("students", "SELECT COUNT(*) AS total FROM students WHERE active = 1", one=True)["total"],
        "students_off": db.query("students", "SELECT COUNT(*) AS total FROM students WHERE active = 0",
                                 one=True)["total"],
        "advisers": db.query("advisers", "SELECT COUNT(*) AS total FROM advisers WHERE active = 1", one=True)["total"],
        "advisers_off": db.query("advisers", "SELECT COUNT(*) AS total FROM advisers WHERE active = 0",
                                 one=True)["total"],
        "first_login": db.query("advisers", "SELECT COUNT(*) AS total FROM advisers WHERE active = 1 "
                                "AND must_change_password = 1", one=True)["total"],
    }
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
    failed = db.query("casework", "SELECT COUNT(*) AS total FROM audit_log WHERE action = 'login_failed' "
                      "AND timestamp >= ?", (since,), one=True)["total"]
    chain_ok, bad_row = audit.verify_chain()
    offsite, offsite_row = audit.verify_offsite()
    return render_template("admin_home.html", counts=counts, archived=archived["total"],
                           waiting=waiting["total"], people=people, failed=failed,
                           chain_ok=chain_ok, bad_row=bad_row, offsite=offsite,
                           events=audit.recent_events(8), table=stats.case_counts())

    
# ---- Create + Read ------------------------------------------------------------------
@bp.route("/users", methods=["GET", "POST"])
@role_required("admin")
def users():
    if request.method == "POST":                       # create an adviser account
        username = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        specialism = request.form.get("specialism", "")
        password = auth.generate_temporary_password()   # random, never chosen by the manager
        errors = auth.account_problems(username, full_name, email, password)
        if specialism not in CATEGORIES:
            errors.append("Choose a specialism from the list.")
        if not errors:
            try:
                new_id = auth.create_account("adviser", username, full_name, email, password, specialism,
                                             temporary=True)
                audit.log_event("adviser_created", f"adviser:{new_id}")
                return show_temporary_password(username, password)
            except ValueError as error:
                errors.append(str(error))
        for error in errors:
            flash(error, "error")
    students = db.query("students", "SELECT id, username, full_name, email, locked_until, active, created_at "
                        "FROM students ORDER BY id")
    advisers = db.query("advisers", "SELECT id, username, full_name, email, specialism, active, created_at "
                        "FROM advisers ORDER BY id")
    return render_template("admin_users.html", students=students, advisers=advisers, categories=CATEGORIES)


def show_temporary_password(username, password):
    """Show the generated password ONCE, straight in the page. Not flash(): flash messages travel
    in the session cookie, which is signed but readable, so the password would sit in the browser."""
    return render_template("admin_temporary_password.html", username=username, password=password)


# ---- Update -------------------------------------------------------------------------
@bp.route("/advisers/<int:adviser_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_adviser(adviser_id):
    adviser = get_adviser(adviser_id)
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        specialism = request.form.get("specialism", "")
        errors = []
        if not auth.NAME_RE.match(full_name):
            errors.append("Full name: letters, spaces, apostrophes or hyphens only.")
        if specialism not in CATEGORIES:
            errors.append("Choose a specialism from the list.")
        if not errors:
            db.execute("advisers", "UPDATE advisers SET full_name = ?, specialism = ? WHERE id = ?",
                       (full_name, specialism, adviser_id))
            audit.log_event("adviser_updated", f"adviser:{adviser_id}:{specialism}")
            flash("Adviser details updated.", "success")
            return redirect(url_for("admin.users"))
        for error in errors:
            flash(error, "error")
    return render_template("admin_adviser_edit.html", adviser=adviser, categories=CATEGORIES)


@bp.route("/advisers/<int:adviser_id>/reset-password", methods=["POST"])
@role_required("admin")
def reset_adviser_password(adviser_id):
    """A new random temporary password, e.g. when the first one expired unused. The adviser must
    replace it at their next login, and it expires after 24 hours (SR23)."""
    adviser = get_adviser(adviser_id)
    password = auth.generate_temporary_password()
    db.execute("advisers", "UPDATE advisers SET password_hash = ?, must_change_password = 1, "
               "temp_password_set_at = ?, failed_logins = 0, locked_until = NULL WHERE id = ?",
               (auth.hash_password(password), db.now(), adviser_id))
    audit.log_event("adviser_password_reset", f"adviser:{adviser_id}")
    return show_temporary_password(adviser["username"], password)


# ---- Delete (soft): deactivate ------------------------------------------------------
@bp.route("/advisers/<int:adviser_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle_adviser(adviser_id):
    """Deactivate instead of delete: their case history and audit entries still make sense.
    A deactivated adviser is logged out on their next click (Flask-Login re-checks)."""
    adviser = get_adviser(adviser_id)
    new_state = 0 if adviser["active"] else 1
    db.execute("advisers", "UPDATE advisers SET active = ? WHERE id = ?", (new_state, adviser_id))
    audit.log_event("adviser_activated" if new_state else "adviser_deactivated", f"adviser:{adviser_id}")
    flash("Adviser account updated.", "success")
    return redirect(url_for("admin.users"))

@bp.route("/students/<int:student_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle_student(student_id):
    """Deactivate instead of delete, as for advisers: their requests and the audit log still make
    sense. A deactivated student cannot log in and is logged out on their next click."""
    student = db.query("students", "SELECT id, active FROM students  WHERE id = ?", (student_id,), one=True)
    if student is None:
        abort(404)
    new_state = 0 if student["active"] else 1
    db.execute("students", "UPDATE students SET active = ? WHERE id = ?", (new_state, student_id))
    audit.log_event("student_activated" if new_state else "student_deactivated", f"student:{student_id}")
    flash("Student account updated", "success")
    return redirect(url_for("admin.users"))


# ---- Oversight ----------------------------------------------------------------------
@bp.route("/stats")
@role_required("admin")
def statistics():
    table = stats.case_counts()
    audit.log_event("stats_viewed")
    return render_template("admin_stats.html", table=table)


@bp.route("/audit")
@role_required("admin")
def audit_log():
    chain_ok, bad_row = audit.verify_chain()
    offsite, offsite_row = audit.verify_offsite()
    audit.log_event("audit_viewed")
    return render_template("admin_audit.html", events=audit.recent_events(), chain_ok=chain_ok,
                           bad_row=bad_row, offsite=offsite, offsite_row=offsite_row)
