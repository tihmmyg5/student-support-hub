"""
admin.py - the service manager's pages. Milestone 4: the overview only, so the role
checks can be tested. Milestone 7 adds accounts, statistics and the audit log.
Separation of duties: the admin sees COUNTS, never the text of a case.
"""
from flask import Blueprint, render_template

import db
from security import role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("")
@role_required("admin")
def home():
    """Metadata only: counts, never the text of a case."""
    counts = db.query("casework", "SELECT status, COUNT(*) AS total FROM cases WHERE archived = 0 "
                      "GROUP BY status")
    archived = db.query("casework", "SELECT COUNT(*) AS total FROM cases WHERE archived = 1", one=True)
    return render_template("admin_home.html", counts=counts, archived=archived["total"])
