"""
resources.py - help resources stored in MongoDB (Milestone 7).
Anyone can read them, logged in or not: they contain no personal data.
Only the service manager can add or remove them, and every change is audited (SR24).
If MongoDB cannot be reached, the page says so instead of crashing (fail securely).
"""
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from pymongo.errors import PyMongoError

import audit
import mongo
from security import role_required

bp = Blueprint("resources", __name__)


@bp.route("/resources")
def public_list():
    category = request.args.get("category", "")
    try:
        items, available = mongo.list_resources(category), True
    except (PyMongoError, RuntimeError):
        current_app.logger.warning("MongoDB unavailable for /resources")
        items, available = [], False
    return render_template("resources.html", resources=items, available=available,
                           categories=mongo.CATEGORIES, chosen=category)


@bp.route("/admin/resources", methods=["GET", "POST"])
@role_required("admin")
def manage():
    if request.method == "POST":
        try:
            new_id = mongo.add_resource(request.form.get("title", ""), request.form.get("category", ""),
                                        request.form.get("summary", ""), request.form.get("link", ""))
            audit.log_event("resource_added", f"resource:{new_id}")
            flash("Resource added.", "success")
            return redirect(url_for("resources.manage"))
        except ValueError as error:
            flash(str(error), "error")
    return render_template("admin_resources.html", resources=mongo.list_resources(),
                           categories=mongo.CATEGORIES)


@bp.route("/admin/resources/<resource_id>/delete", methods=["POST"])
@role_required("admin")
def delete(resource_id):
    if mongo.delete_resource(resource_id):
        audit.log_event("resource_deleted", f"resource:{resource_id}")
        flash("Resource removed.", "success")
    else:
        flash("That resource no longer exists.", "error")
    return redirect(url_for("resources.manage"))
