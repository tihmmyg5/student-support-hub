"""
dashboards.py - what each role sees on its dashboard: the important numbers and links on one page.
Every query is limited to the logged-in user's own data (need-to-know, SR8) and uses ? placeholders (SR1).
The service manager's dashboard is admin.home (metadata only, never case text).
"""
from flask import current_app
from pymongo.errors import PyMongoError

import db
import mongo


def _count(sql, params):
    return db.query("casework", sql, params, one=True)["total"]


def student_summary(student_id):
    """A student's own requests: counts by stage, and the five most recently updated."""
    mine = "SELECT COUNT(*) AS total FROM cases WHERE student_id = ? AND archived = 0 AND status = ?"
    counts = {
        "open": _count(mine, (student_id, "Open")),
        "in_progress": _count(mine, (student_id, "In progress")),
        "closed": _count(mine, (student_id, "Closed")),
        "withdrawn": _count("SELECT COUNT(*) AS total FROM cases WHERE student_id = ? AND archived = 1",
                            (student_id,)),
    }
    recent = db.query("casework", "SELECT id, title, category, status, COALESCE(updated_at, created_at) AS changed "
                      "FROM cases WHERE student_id = ? AND archived = 0 ORDER BY changed DESC LIMIT 5",
                      (student_id,))
    return {"counts": counts, "recent": recent, "resources": _help_links()}


def adviser_summary(adviser):
    """An adviser's workload: their specialism's queue and the cases assigned to them."""
    counts = {
        "waiting": _count("SELECT COUNT(*) AS total FROM cases WHERE adviser_id IS NULL AND category = ? "
                          "AND status != 'Closed' AND archived = 0", (adviser.specialism,)),
        "in_progress": _count("SELECT COUNT(*) AS total FROM cases WHERE adviser_id = ? AND status != 'Closed'",
                              (adviser.id,)),
        "urgent": _count("SELECT COUNT(*) AS total FROM cases WHERE adviser_id = ? AND status != 'Closed' "
                         "AND priority IN ('High', 'Urgent')", (adviser.id,)),
        "closed": _count("SELECT COUNT(*) AS total FROM cases WHERE adviser_id = ? AND status = 'Closed'",
                         (adviser.id,)),
    }
    recent = db.query("casework", "SELECT id, title, status, priority, COALESCE(updated_at, created_at) AS changed "
                      "FROM cases WHERE adviser_id = ? AND status != 'Closed' ORDER BY "
                      "CASE priority WHEN 'Urgent' THEN 0 WHEN 'High' THEN 1 WHEN 'Normal' THEN 2 ELSE 3 END, "
                      "changed DESC LIMIT 5", (adviser.id,))
    return {"counts": counts, "recent": recent}


def _help_links():
    """Up to three public help links from MongoDB; the dashboard still works if Atlas is down."""
    try:
        return mongo.list_resources()[:3]
    except (PyMongoError, RuntimeError):
        current_app.logger.warning("MongoDB unavailable for the dashboard help links")
        return []