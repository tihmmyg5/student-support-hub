"""
auth.py - register, log in, log out (Flask-Login + Argon2id).
Each role has its own database file, so the login form asks for the role and
checks ONLY that role's file. Passwords are stored as Argon2id hashes.
"""
import os
import re
import secrets
import string
from datetime import datetime, timedelta, timezone

import click
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

import audit
import db
from extensions import limiter, login_manager
from models import ROLE_CLASSES

bp = Blueprint("auth", __name__, cli_group=None)   # cli_group=None: "flask create-admin"

# role -> the database file that holds that role's accounts
ROLE_DB = {"student": "students", "adviser": "advisers", "admin": "admins"}

# Fixed SQL for each table: SQL is never built from user input (SQL injection)
FIND_BY_USERNAME = {
    "students": "SELECT * FROM students WHERE username = ?",
    "advisers": "SELECT * FROM advisers WHERE username = ?",
    "admins": "SELECT * FROM admins WHERE username = ?",
}
FIND_BY_ID = {
    "students": "SELECT * FROM students WHERE id = ?",
    "advisers": "SELECT * FROM advisers WHERE id = ?",
    "admins": "SELECT * FROM admins WHERE id = ?",
}
TAKEN = {
    "students": "SELECT id FROM students WHERE username = ? OR email = ?",
    "advisers": "SELECT id FROM advisers WHERE username = ? OR email = ?",
    "admins": "SELECT id FROM admins WHERE username = ? OR email = ?",
}
SET_PASSWORD = {
    "students": "UPDATE students SET password_hash = ? WHERE id = ?",
    "advisers": "UPDATE advisers SET password_hash = ? WHERE id = ?",
    "admins": "UPDATE admins SET password_hash = ? WHERE id = ?",
}
# Changing your own password also ends the "temporary password" state (advisers, SR23)
CHANGE_PASSWORD = {
    "students": "UPDATE students SET password_hash = ? WHERE id = ?",
    "advisers": "UPDATE advisers SET password_hash = ?, must_change_password = 0, "
                "temp_password_set_at = NULL WHERE id = ?",
    "admins": "UPDATE admins SET password_hash = ? WHERE id = ?",
}
RECORD_FAILURE = {
    "students": "UPDATE students SET failed_logins = ?, locked_until = ? WHERE id = ?",
    "advisers": "UPDATE advisers SET failed_logins = ?, locked_until = ? WHERE id = ?",
    "admins": "UPDATE admins SET failed_logins = ?, locked_until = ? WHERE id = ?",
}
RESET_FAILURES = {
    "students": "UPDATE students SET failed_logins = 0, locked_until = NULL WHERE id = ?",
    "advisers": "UPDATE advisers SET failed_logins = 0, locked_until = NULL WHERE id = ?",
    "admins": "UPDATE admins SET failed_logins = 0, locked_until = NULL WHERE id = ?",
}

# Allow-lists: say what IS allowed instead of trying to block bad input
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z' \-]{1,59}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,180}\.[A-Za-z]{2,24}$")

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
TEMP_PASSWORD_HOURS = 24          # an unused temporary password stops working after this (SR23)

# Argon2id: the password-hashing algorithm OWASP recommends first. It is slow and
# memory-hard on purpose, so guessing millions of passwords with a GPU is expensive.
hasher = PasswordHasher()

# A real hash of a random value: a wrong username takes as long as a wrong password,
# so an attacker cannot tell which usernames exist (user enumeration).
DUMMY_HASH = hasher.hash("not-a-real-password-just-for-timing")

login_manager.login_view = "auth.login"            # not logged in -> sent here
login_manager.login_message = "Please log in to continue."
login_manager.session_protection = "strong"        # session tied to browser + IP fingerprint


# ---- Passwords -------------------------------------------------------------------------
def hash_password(password):
    return hasher.hash(password)


def password_matches(password_hash, password):
    try:
        return hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# ---- Password policy (NIST SP 800-63B / NCSC) --------------------------------------------
# Length and a blocklist, not composition rules: "must contain upper, lower and a digit" pushes
# people towards predictable patterns such as "Password1!", which attackers try first.
MIN_PASSWORD, MAX_PASSWORD = 12, 128
BLOCKLIST_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "common_passwords.txt")
SERVICE_WORDS = ("studentsupporthub", "supporthub", "leedstrinity")   # guessable from context


def load_blocklist():
    """The 20,000 most common passwords, in lower case (lines starting with # are notes)."""
    with open(BLOCKLIST_FILE, encoding="utf-8") as words:
        return frozenset(line.strip() for line in words if line.strip() and not line.startswith("#"))


COMMON_PASSWORDS = load_blocklist()


def password_problems(password, username=""):
    """Return a list of reasons the password is too weak (empty list = OK).
    Long passphrases such as 'seaside lamp tuesday' are welcome: no forced symbols or digits."""
    problems = []
    lowered = password.lower()
    core = lowered.rstrip("0123456789!@#$%^&*()-_=+.?~ ")          # "Password2026!" -> "password"
    squashed = re.sub(r"[^a-z0-9]", "", lowered)
    if len(password) < MIN_PASSWORD:
        problems.append(f"Password must be at least {MIN_PASSWORD} characters (a few words work well).")
    if len(password) > MAX_PASSWORD:
        problems.append(f"Password must be at most {MAX_PASSWORD} characters.")
    if lowered in COMMON_PASSWORDS or core in COMMON_PASSWORDS:
        problems.append("That password is too common. Choose something less predictable.")
    if len(set(lowered)) < 4:
        problems.append("Password must not repeat the same few characters.")
    if username and username.lower() in lowered:
        problems.append("Password must not contain your username.")
    if any(word in squashed for word in SERVICE_WORDS):
        problems.append("Password must not contain the name of this service.")
    return problems


def generate_temporary_password(length=16):
    """A random temporary password for a new adviser (secrets = cryptographically secure,
    unlike random). The manager never invents one, so it is never weak or reused."""
    alphabet = string.ascii_letters + string.digits + "-_!?"
    while True:
        candidate = "".join(secrets.choice(alphabet) for _ in range(length))
        if not password_problems(candidate):
            return candidate


def account_problems(username, full_name, email, password):
    """Server-side checks for any new account. Returns a list of errors."""
    errors = []
    if not USERNAME_RE.match(username):
        errors.append("Username: 3-20 letters, numbers or underscores.")
    if not NAME_RE.match(full_name):
        errors.append("Full name: letters, spaces, apostrophes or hyphens only.")
    if not EMAIL_RE.match(email) or len(email) > 254:
        errors.append("Enter a valid email address.")
    errors.extend(password_problems(password, username))
    return errors


# ---- Accounts --------------------------------------------------------------------------
def create_account(role, username, full_name, email, password, specialism=None, temporary=False):
    """Insert a new account into that role's database. Returns its id.
    temporary=True: the password was set by the service manager, so the adviser
    must replace it at first login (SR23)."""
    table = ROLE_DB[role]
    if db.query(table, TAKEN[table], (username, email), one=True):
        raise ValueError("That username or email is already registered.")
    values = (username, full_name, email, hash_password(password), db.now())
    if role == "student":
        return db.execute("students", "INSERT INTO students (username, full_name, email, "
                          "password_hash, created_at) VALUES (?, ?, ?, ?, ?)", values)
    if role == "adviser":
        return db.execute("advisers", "INSERT INTO advisers (username, full_name, email, "
                          "password_hash, created_at, specialism, must_change_password, "
                          "temp_password_set_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                          values + (specialism, int(temporary), db.now() if temporary else None))
    return db.execute("admins", "INSERT INTO admins (username, full_name, email, "
                      "password_hash, created_at) VALUES (?, ?, ?, ?, ?)", values)


def find_account(role, username):
    table = ROLE_DB[role]
    return db.query(table, FIND_BY_USERNAME[table], (username,), one=True)


@login_manager.user_loader
def load_user(user_id):
    """Zero Trust: Flask-Login calls this on EVERY request. The account is re-read from
    its own database, so a deleted or deactivated account loses access straight away."""
    role, _, number = user_id.partition(":")
    if role not in ROLE_DB or not number.isdigit():
        return None
    table = ROLE_DB[role]
    row = db.query(table, FIND_BY_ID[table], (int(number),), one=True)
    if row is None:
        return None
    user = ROLE_CLASSES[role](row)
    return user if user.is_active else None


def temporary_password_expired(row):
    """True if an adviser is still on the manager's temporary password and it is over 24 hours old."""
    set_at = row["temp_password_set_at"]
    if not row["must_change_password"] or not set_at:
        return False
    return datetime.now(timezone.utc) - datetime.fromisoformat(set_at) > timedelta(hours=TEMP_PASSWORD_HOURS)


# ---- Account lockout (5 wrong passwords = locked for 15 minutes) -----------------------
def is_locked(row):
    until = row["locked_until"]
    return bool(until) and datetime.fromisoformat(until) > datetime.now(timezone.utc)


def record_failed_login(table, row):
    failures = row["failed_logins"] + 1
    locked_until = None
    if failures >= MAX_FAILED_LOGINS:
        locked_until = (datetime.now(timezone.utc) + timedelta(minutes=LOCK_MINUTES)).isoformat()
    db.execute(table, RECORD_FAILURE[table], (failures, locked_until, row["id"]))
    return locked_until is not None


# ---- Pages -----------------------------------------------------------------------------
@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def register():
    """Students register themselves. Advisers and admins never can (least privilege)."""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        errors = account_problems(username, full_name, email, password)
        if not errors:
            try:
                new_id = create_account("student", username, full_name, email, password)
                audit.log_event("register", f"student:{new_id}", "student", new_id)
            except ValueError as error:
                errors.append(str(error))
        if not errors:
            flash("Account created. You can now log in.", "success")
            return redirect(url_for("auth.login"))
        for error in errors:
            flash(error, "error")
    return render_template("register.html")


def end_current_session():
    """Logging in while already logged in ends the old session first, recorded like a logout (SR10)."""
    if current_user.is_authenticated:
        audit.log_event("logout")
    logout_user()
    session.clear()                              # new session: stops session fixation


def start_session(role, row):
    """Password (and, if switched on, the MFA code) checked: start a fresh session."""
    end_current_session()                              # new session: stops session fixation
    user = ROLE_CLASSES[role](row)
    login_user(user)                             # remember=False: no long-lived cookie
    session.permanent = True                     # expires after 20 minutes without a click
    audit.log_event("login", f"{role}:{row['id']}", role, row["id"])
    flash(f"Welcome, {row['full_name']}.", "success")
    return redirect(url_for("dashboard"))


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if request.method == "POST":
        role = request.form.get("role", "")
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if role not in ROLE_DB:
            abort(400)
        table = ROLE_DB[role]
        row = find_account(role, username)
        if row is None:
            password_matches(DUMMY_HASH, password)            # same time as a real check
        elif is_locked(row):
            audit.log_event("login_blocked_locked", f"{role}:{row['id']}")
            flash("Too many failed attempts. Try again in 15 minutes.", "error")
            return render_template("login.html", role=role, username=username), 429
        elif role in ("student" , "adviser") and not row["active"]:
            password_matches(DUMMY_HASH, password)               # deactivated: same time, same message
            row = None
        elif not password_matches(row["password_hash"], password):
            if record_failed_login(table, row):
                audit.log_event("account_locked", f"{role}:{row['id']}")
            row = None
        if row is None:
            audit.log_event("login_failed", f"{role}:{username[:20]}")
            flash("Incorrect username, password or role.", "error")   # one message for every failure
            # keep what they typed (role, username; never the password): the same for a wrong
            # password and an unknown user, so it reveals nothing new
            return render_template("login.html", role=role, username=username), 401
        db.execute(table, RESET_FAILURES[table], (row["id"],))
        if role == "adviser" and temporary_password_expired(row):      # checked only after the right
            audit.log_event("temp_password_expired", f"adviser:{row['id']}")   # password: no enumeration
            flash("Your temporary password has expired. Ask the service manager for a new one.", "error")
            return render_template("login.html", role=role, username=username), 401
        if hasher.check_needs_rehash(row["password_hash"]):           # stronger settings later: upgrade
            db.execute(table, SET_PASSWORD[table], (hash_password(password), row["id"]))
        if role in ("adviser", "admin") and row ["totp_enabled"]:     # 2-step login is on (SR20)
            end_current_session()
            session["mfa_pending"] = {"role":role, "id": row["id"]}
            return redirect(url_for("mfa.verify"))

        return start_session(role, row)
    return render_template("login.html")


@bp.route("/account/password", methods=["GET", "POST"])
@login_required
def change_password():
    """Every role can change their password (an adviser's temporary one first of all)."""
    if request.method == "POST":
        current = request.form.get("current_password", "")
        new = request.form.get("new_password", "")
        if not password_matches(current_user.password_hash, current):
            flash("Your current password is not right.", "error")
        else:
            errors = password_problems(new, current_user.username)
            if new == current:
                errors.append("Choose a different password from your current one.")
            if not errors:
                db.execute(current_user.table, CHANGE_PASSWORD[current_user.table],
                           (hash_password(new), current_user.id))
                audit.log_event("password_changed")
                flash("Password changed.", "success")
                return redirect(url_for("dashboard"))
            for error in errors:
                flash(error, "error")
    return render_template("change_password.html")


# Pages an adviser may still open while on a temporary password
ALLOWED_WITH_TEMPORARY_PASSWORD = {"auth.change_password", "auth.logout", "auth.login", "static"}


@bp.before_app_request
def require_own_password():
    """An adviser still using the manager's temporary password can only change it or log out (SR23)."""
    if (current_user.is_authenticated and current_user.role == "adviser"
            and current_user.must_change_password
            and request.endpoint not in ALLOWED_WITH_TEMPORARY_PASSWORD):
        flash("Please replace your temporary password before you continue.", "error")
        return redirect(url_for("auth.change_password"))
    return None


@bp.route("/logout", methods=["POST"])
def logout():
    if current_user.is_authenticated:
        audit.log_event("logout")
    logout_user()
    session.clear()
    flash("You have logged out.", "success")
    return redirect(url_for("home"))


@bp.cli.command("create-admin")
@click.option("--username", prompt=True)
@click.option("--full-name", prompt=True)
@click.option("--email", prompt=True)
@click.password_option()
def create_admin_command(username, full_name, email, password):
    """Create the service manager account (admins.db). Run once."""
    errors = account_problems(username, full_name, email.lower(), password)
    if errors:
        raise click.ClickException(" ".join(errors))
    try:
        new_id = create_account("admin", username, full_name, email.lower(), password)
        audit.log_event("admin_created", f"admin:{new_id}", "system", None)
    except ValueError as error:
        raise click.ClickException(str(error))
    click.echo(f"Admin account '{username}' created.")
