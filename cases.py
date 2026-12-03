"""
cases.py - the student side of a support request: full CRUD.
  Create  -> /cases/new                 Read   -> /cases, /cases/<id>
  Update  -> /cases/<id>/edit           Delete -> /cases/<id>/archive (soft delete)
Case text is encrypted before it is saved. Every page checks ownership, so a student
can never open another student's case by changing the number in the address (IDOR).
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

import audit
import crypto
import db
from security import role_required

bp = Blueprint("cases", __name__, url_prefix="/cases")

CATEGORIES = ("Academic", "Financial", "Wellbeing", "Disability", "Accommodation", "Other")


# ---- Helpers shared with adviser.py ---------------------------------------------------
def get_case(case_id):
    return db.query("casework", "SELECT * FROM cases WHERE id = ?", (case_id,), one=True)


def case_problems(category, title, description):
    """Allow-list validation, done on the server (the browser's checks can be bypassed)."""
    errors = []
    if category not in CATEGORIES:
        errors.append("Choose a category from the list.")
    if not 5 <= len(title) <= 120:
        errors.append("Title: 5-120 characters.")
    if not 20 <= len(description) <= 2000:
        errors.append("Description: 20-2000 characters.")
    return errors


def add_note(case_id, author_role, author_id, body, internal):
    db.execute("casework", "INSERT INTO case_notes (case_id, author_role, author_id, body, is_internal, "
               "created_at) VALUES (?, ?, ?, ?, ?, ?)",
               (case_id, author_role, author_id, crypto.encrypt(body), int(internal), db.now()))


def list_notes(case_id, include_internal):
    sql = "SELECT * FROM case_notes WHERE case_id = ?"
    if not include_internal:
        sql += " AND is_internal = 0"          # students never receive internal notes
    rows = db.query("casework", sql + " ORDER BY id", (case_id,))
    return [dict(row, body=crypto.decrypt(row["body"])) for row in rows]


def own_case_or_403(case_id):
    case = get_case(case_id)
    if case is None:
        abort(404)
    if not current_user.can_view_case(case):   # ownership check lives in models.Student
        abort(403)
    return case


# ---- Read ---------------------------------------------------------------------------
@bp.route("")
@role_required("student")
def list_cases():
    show_archived = request.args.get("archived") == "1"
    cases = db.query("casework", "SELECT id, category, title, status, priority, created_at, archived "
                     "FROM cases WHERE student_id = ? AND archived = ? ORDER BY id DESC",
                     (current_user.id, int(show_archived)))
    return render_template("cases_list.html", cases=cases, show_archived=show_archived)


@bp.route("/<int:case_id>")
@role_required("student")
def view(case_id):
    case = own_case_or_403(case_id)
    audit.log_event("case_viewed", f"case:{case_id}")
    return render_template("case_view.html", case=case, description=crypto.decrypt(case["description"]),
                           notes=list_notes(case_id, include_internal=False),
                           can_edit=current_user.can_change_case(case))


# ---- Create -------------------------------------------------------------------------
@bp.route("/new", methods=["GET", "POST"])
@role_required("student")
def new():
    if request.method == "POST":
        category = request.form.get("category", "")
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        errors = case_problems(category, title, description)
        if not errors:
            case_id = db.execute(
                "casework", "INSERT INTO cases (student_id, category, title, description, created_at, "
                "updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (current_user.id, category, title, crypto.encrypt(description), db.now(), db.now()))
            audit.log_event("case_created", f"case:{case_id}")
            flash("Your request has been sent to the Student Support Service.", "success")
            return redirect(url_for("cases.view", case_id=case_id))
        for error in errors:
            flash(error, "error")
    return render_template("case_form.html", categories=CATEGORIES, case=None, description="")


# ---- Update -------------------------------------------------------------------------
@bp.route("/<int:case_id>/edit", methods=["GET", "POST"])
@role_required("student")
def edit(case_id):
    case = own_case_or_403(case_id)
    if not current_user.can_change_case(case):
        flash("This request can no longer be edited because an adviser is working on it.", "error")
        return redirect(url_for("cases.view", case_id=case_id))
    if request.method == "POST":
        category = request.form.get("category", "")
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        errors = case_problems(category, title, description)
        if not errors:
            # "AND adviser_id IS NULL" again: an adviser might have taken it a second ago
            db.execute("casework", "UPDATE cases SET category = ?, title = ?, description = ?, updated_at = ? "
                       "WHERE id = ? AND student_id = ? AND adviser_id IS NULL",
                       (category, title, crypto.encrypt(description), db.now(), case_id, current_user.id))
            audit.log_event("case_edited", f"case:{case_id}")
            flash("Your request has been updated.", "success")
            return redirect(url_for("cases.view", case_id=case_id))
        for error in errors:
            flash(error, "error")
    return render_template("case_form.html", categories=CATEGORIES, case=case,
                           description=crypto.decrypt(case["description"]))


# ---- Delete (soft): archive -----------------------------------------------------------
@bp.route("/<int:case_id>/archive", methods=["POST"])
@role_required("student")
def archive(case_id):
    """Soft delete: the case leaves the student's list and every queue, but the record and
    its audit trail stay until the retention period ends (flask purge-closed)."""
    case = own_case_or_403(case_id)
    if not case["archived"]:
        db.execute("casework", "UPDATE cases SET archived = 1, archived_at = ?, status = 'Closed', "
                   "closed_at = COALESCE(closed_at, ?), updated_at = ? WHERE id = ? AND student_id = ?",
                   (db.now(), db.now(), db.now(), case_id, current_user.id))
        audit.log_event("case_archived", f"case:{case_id}")
        flash("The request has been withdrawn and archived.", "success")
    return redirect(url_for("cases.list_cases"))


# ---- Messages -----------------------------------------------------------------------
@bp.route("/<int:case_id>/reply", methods=["POST"])
@role_required("student")
def reply(case_id):
    case = own_case_or_403(case_id)
    body = request.form.get("body", "").strip()
    if case["status"] == "Closed":
        flash("This request is closed.", "error")
    elif not 1 <= len(body) <= 2000:
        flash("Message: 1-2000 characters.", "error")
    else:
        add_note(case_id, "student", current_user.id, body, internal=False)
        audit.log_event("student_replied", f"case:{case_id}")
        flash("Message sent to your adviser.", "success")
    return redirect(url_for("cases.view", case_id=case_id))
