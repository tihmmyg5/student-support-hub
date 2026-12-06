"""
db.py is the sole file that interacts with the SQLite databases, ensuring that database access is 
centralised and easily secured.
Four separate databases: students.db, advisers.db, admins.db (designated for each respective job)    ← line 4
and casework.db, ensuring that the compromise of one file does not jeopardise the others (SR15).
Each inquiry utilises ? placeholders, ensuring that user input is not mixed with SQL (no SQL injection,   ← line 6
SR1). The command "flask --app app init-db" interprets schema.sql and generates all four files.
"""
import os
import sqlite3
from datetime import datetime, timezone

import click
from flask import current_app, g
from flask.cli import with_appcontext

DB_NAMES = ("students", "advisers", "admins", "casework")

def now():
    """The time in UTC, as text such as 2026-11-03T17:05:00+00:00."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_db(name):
    """Open one database file (once per request) and return the connection."""
    if name not in DB_NAMES:
        raise ValueError(f"Unknown database: {name}")
    if "dbs" not in g:
        g.dbs = {}
    if name not in g.dbs:
        conn = sqlite3.connect(current_app.config["DATABASES"][name])
        conn.row_factory = sqlite3.Row          # rows behave like dictionaries
        conn.execute("PRAGMA foreign_keys = ON")
        g.dbs[name] = conn
    return g.dbs[name]


def close_dbs(error=None):
    """Close every database opened during this request."""
    for conn in g.pop("dbs", {}).values():
        conn.close()


# Protection against SQL injection
def query(name, sql, params=(), one=False):
    """Run a SELECT. one=True gives the first row (or None)."""
    rows = get_db(name).execute(sql, params).fetchall()
    if one:
        return rows[0] if rows else None
    return rows


def execute(name, sql, params=()):
    """Run an INSERT, UPDATE or DELETE, save it, and return the new row's id."""
    conn = get_db(name)
    cursor = conn.execute(sql, params)
    conn.commit()
    return cursor.lastrowid


def read_schema():
    """Divide schema.sql into individual SQL segments for each database file."""
    blocks, current = {}, None
    path = os.path.join(current_app.root_path, "schema.sql")
    with open(path, encoding="utf-8") as schema_file:
        for line in schema_file:
            if line.startswith("-- @db "):
                current = line.split()[2]
                blocks[current] = ""
            elif current:
                blocks[current] += line
    return blocks


def init_db():
    """Create the tables in all four files (safe to run again)."""
    for name, sql in read_schema().items():
        get_db(name).executescript(sql)
    upgrade_existing_tables()


@click.command("init-db")
@with_appcontext
def init_db_command():
    init_db()
    click.echo("Created students.db, advisers.db, admins.db and casework.db.")  


def upgrade_existing_tables():
    """Older databases were made before students had an 'active' column. CREATE TABLE IF NOT EXISTS
    does not change an existing table, so add the column once; every existing student stays active."""
    conn = get_db("students")
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(students)")]
    if "active" not in columns:
        conn.execute("ALTER TABLE students ADD COLUMN active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))")
        conn.commit()


def init_app(app):
    app.teardown_appcontext(close_dbs)
    app.cli.add_command(init_db_command)