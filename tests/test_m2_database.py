"""Milestone 2: four SQLite files, parameterised SQL, an append-only audit table, and MongoDB."""
import sqlite3

import pytest

import db
import mongo
from app import app as flask_app


def test_init_db_creates_every_table(client):
    expected = {"students": {"students"}, "advisers": {"advisers"}, "admins": {"admins"},
                "casework": {"cases", "case_notes", "audit_log"}}
    for name, tables in expected.items():
        conn = sqlite3.connect(flask_app.config["DATABASES"][name])
        found = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        conn.close()
        assert tables <= found


def test_init_db_command_runs(client):
    result = flask_app.test_cli_runner().invoke(args=["init-db"])
    assert "Created students.db" in result.output


def test_parameterised_query_blocks_sql_injection(client):
    with flask_app.app_context():
        db.execute("students", "INSERT INTO students (username, full_name, email, password_hash, created_at) "
                   "VALUES (?, ?, ?, ?, ?)", ("amara", "Amara Obi", "amara@example.ac.uk", "x", db.now()))
        attack = "' OR '1'='1"
        assert db.query("students", "SELECT * FROM students WHERE username = ?", (attack,)) == []


def test_case_notes_need_a_real_case(client):
    with flask_app.app_context():
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("casework", "INSERT INTO case_notes (case_id, author_role, author_id, body, created_at) "
                       "VALUES (?, ?, ?, ?, ?)", (999, "adviser", 1, "x", db.now()))


def test_audit_table_refuses_update_and_delete(client):
    with flask_app.app_context():
        db.execute("casework", "INSERT INTO audit_log (timestamp, action, prev_hash, hash) VALUES (?, ?, ?, ?)",
                   (db.now(), "test", "GENESIS", "x"))
        with pytest.raises(sqlite3.IntegrityError):       # the trigger says no
            db.execute("casework", "UPDATE audit_log SET action = 'edited'")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("casework", "DELETE FROM audit_log")


def test_seed_resources_stores_only_public_data(client):
    """MongoDB (mongomock in tests) gets the starter resources, with no personal fields (SR24)."""
    result = flask_app.test_cli_runner().invoke(args=["seed-resources"])
    assert "MongoDB resources: 4." in result.output
    with flask_app.app_context():
        for item in mongo.list_resources():
            assert set(item) <= {"_id", "id", "title", "category", "summary", "url"}
            assert item["url"].startswith("https://")


def test_mongo_refuses_operator_injection(client):
    """A filter such as {"$ne": ""} or a "$where" value must never reach MongoDB as an operator."""
    with flask_app.app_context():
        with pytest.raises(ValueError):
            mongo.clean_text({"$ne": ""}, "Title", 100)
        with pytest.raises(ValueError):
            mongo.clean_text("$where", "Title", 100)
        with pytest.raises(ValueError):
            mongo.add_resource("Fake", "Academic", "Phishing link", "http://example.com")   # not https
        assert mongo.delete_resource({"$ne": ""}) is False
        assert mongo.list_resources("$where") == mongo.list_resources()   # unknown category = no filter