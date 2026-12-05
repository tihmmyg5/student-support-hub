"""
adviser.py - the adviser's workflow: queue, assign, reply, internal notes, status.
Need-to-know: an adviser sees unassigned cases in THEIR specialism and cases assigned
to THEM. Everything else is refused with 403.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

import audit
import crypto
import db
from cases import add_note, get_case, list_notes
from security import role_required

bp = Blueprint("adviser", __name__, url_prefix="/adviser")

STATUSES = ("Open", "In progress", "Closed")
PRIORITIES = ("Low", "Normal", "High", "Urgent")

def adviser_case_or_403(case_id, must_be_assigned=False):
    case = get_case(case_id)
    if case is None:
        abort(404)
    allowed = (current_user.can_change_case(case) if must_be_assigned
               else current_user.can_view_case(case))
    if not allowed:                                              # need-to-know lives in models.Adviser
        abort(403)
    if must_be_assigned and case["archived"]:
        abort(403)
    return case


@bp.route("")
@role_required("adviser")
def queue():
    waiting = db.query("casework", "SELECT id, category, title, priority, created_at FROM cases "
                       "WHERE adviser_id IS NULL AND category = ? AND status != 'Closed' AND archived = 0 "
                       "ORDER BY id", (current_user.specialism,))
    mine = db.query("casework", "SELECT id, category, title, status, priority, created_at FROM cases "
                    "WHERE adviser_id = ? ORDER BY status = 'Closed', id DESC", (current_user.id,))
    return render_template("adviser_queue.html", queue=waiting, mine=mine)


@bp.route("/cases/<int:case_id>")
@role_required("adviser")
def case(case_id):
    found = adviser_case_or_403(case_id)
    audit.log_event("case_viewed", f"case:{case_id}")
    student = db.query("students", "SELECT full_name FROM students WHERE id = ?",
                       (found["student_id"],), one=True)
    return render_template("adviser_case.html", case=found, student=student,
                           description=crypto.decrypt(found["description"]),
                           notes=list_notes(case_id, include_internal=True),
                           statuses=STATUSES, priorities=PRIORITIES)


@bp.route("/cases/<int:case_id>/assign", methods=["POST"])
@role_required("adviser")
def assign(case_id):
    found = adviser_case_or_403(case_id)
    if found["adviser_id"] is None:
        # "AND adviser_id IS NULL": if two advisers click at once, only the first wins
        db.execute("casework", "UPDATE cases SET adviser_id = ?, status = 'In progress', updated_at = ? "
                   "WHERE id = ? AND adviser_id IS NULL", (current_user.id, db.now(), case_id))
        # Read it back: only the adviser whose UPDATE won is told so, and only that is audited
        now = db.query("casework", "SELECT adviser_id FROM cases WHERE id = ?", (case_id,), one=True)
        if now["adviser_id"] != current_user.id:
            flash("Another adviser took this case a moment ago.", "error")
            return redirect(url_for("adviser.queue"))
        audit.log_event("case_assigned", f"case:{case_id}")
        flash("The case is now assigned to you.", "success")
    return redirect(url_for("adviser.case", case_id=case_id))


@bp.route("/cases/<int:case_id>/note", methods=["POST"])
@role_required("adviser")
def note(case_id):
    adviser_case_or_403(case_id, must_be_assigned=True)
    body = request.form.get("body", "").strip()
    internal = request.form.get("internal") == "yes"
    if not 1 <= len(body) <= 2000:
        flash("Note: 1-2000 characters.", "error")
    else:
        add_note(case_id, "adviser", current_user.id, body, internal)
        audit.log_event("internal_note_added" if internal else "adviser_replied", f"case:{case_id}")
        flash("Internal note saved." if internal else "Reply sent to the student.", "success")
    return redirect(url_for("adviser.case", case_id=case_id))


@bp.route("/cases/<int:case_id>/status", methods=["POST"])
@role_required("adviser")
def status(case_id):
    adviser_case_or_403(case_id, must_be_assigned=True)
    new_status = request.form.get("status", "")
    priority = request.form.get("priority", "")
    if new_status not in STATUSES or priority not in PRIORITIES:
        abort(400)
    closed_at = db.now() if new_status == "Closed" else None
    db.execute("casework", "UPDATE cases SET status = ?, priority = ?, closed_at = ?, updated_at = ? "
               "WHERE id = ?", (new_status, priority, closed_at, db.now(), case_id))
    audit.log_event("case_closed" if new_status == "Closed" else "case_updated",
                    f"case:{case_id}:{new_status}:{priority}")
    flash(f"Case updated: {new_status}, {priority} priority.", "success")
    return redirect(url_for("adviser.case", case_id=case_id))
