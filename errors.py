"""
errors.py - one blueprint handles every error page for the whole app.
Users see a short, friendly message. They never see code, stack traces or database details,
which would help an attacker (information disclosure).
"""
from flask import Blueprint, current_app, render_template
from flask_wtf.csrf import CSRFError

bp = Blueprint("errors", __name__)

ERROR_TEXT = {
    400: ("Bad request", "The form had invalid data or its security token had expired. Go back and try again."),
    403: ("Not allowed", "Your account does not have access to this page."),
    404: ("Not found", "That page does not exist."),
    405: ("Not allowed", "That action is not allowed here."),
    413: ("Too large", "That request was too large."),
    429: ("Too many requests", "Please wait a minute and try again."),
    500: ("Something went wrong", "The error has been noted. Please try again later."),
}


def error_page(code):
    title, message = ERROR_TEXT.get(code, ERROR_TEXT[500])
    return render_template("error.html", code=code, title=title, message=message), code


@bp.app_errorhandler(CSRFError)
def csrf_error(error):
    return error_page(400)


@bp.app_errorhandler(400)
@bp.app_errorhandler(403)
@bp.app_errorhandler(404)
@bp.app_errorhandler(405)
@bp.app_errorhandler(413)
@bp.app_errorhandler(429)
@bp.app_errorhandler(500)
def handle_error(error):
    code = getattr(error, "code", 500) or 500
    if code == 500:
        current_app.logger.error("Server error: %s", error)   # details go to the log, not the user
    return error_page(code)