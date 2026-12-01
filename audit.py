"""
audit.py - the tamper-evident audit log (casework.db, table audit_log).
Every important action adds a row. Each row stores the hash of the row before it
(a hash chain), so changing or removing any old row breaks every hash after it.
The database triggers in schema.sql also refuse UPDATE and DELETE on this table.
Each event is also copied to MongoDB (security_events) as an off-site check. The copy holds
only the row number, the time and a keyed hash (HMAC-SHA256) made with a key that never leaves
the server, so without that key nothing in Atlas can be read, guessed or linked to a person
(pseudonymisation, UK GDPR Art. 4(5); SR10, SR24).
"""
import hashlib
import hmac
import os
import secrets

from flask import current_app
from flask_login import current_user
from pymongo.errors import PyMongoError

import db
import mongo

GENESIS = "GENESIS"          # the "previous hash" of the very first row


def _row_hash(prev_hash, timestamp, actor_role, actor_id, action, target):
    text = f"{prev_hash}|{timestamp}|{actor_role}|{actor_id}|{action}|{target}"
    return hashlib.sha256(text.encode()).hexdigest()


def log_event(action, target="", actor_role=None, actor_id=None):
    """Add one row. The actor is the logged-in user unless given (e.g. a failed login)."""
    if actor_role is None and current_user and current_user.is_authenticated:
        actor_role, actor_id = current_user.role, current_user.id
    last = db.query("casework", "SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1", one=True)
    prev_hash = last["hash"] if last else GENESIS
    timestamp = db.now()
    row_hash = _row_hash(prev_hash, timestamp, actor_role, actor_id, action, target)
    row_id = db.execute("casework", "INSERT INTO audit_log (timestamp, actor_role, actor_id, action, "
                        "target, prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (timestamp, actor_role, actor_id, action, target, prev_hash, row_hash))
    mirror_event(row_id, timestamp, row_hash)


def _audit_key():
    """The off-site key: STUDENTHUB_AUDIT_KEY (hex) in production, otherwise 32 random bytes in
    instance/<env>/audit.key. It stays on the server and is never sent to MongoDB or Git."""
    key = os.environ.get("STUDENTHUB_AUDIT_KEY")
    if key:
        return bytes.fromhex(key)
    path = current_app.config["AUDIT_KEY_FILE"]
    if not os.path.exists(path):
        with open(path, "wb") as key_file:
            key_file.write(secrets.token_bytes(32))
        os.chmod(path, 0o600)                     # only your Mac user account can read it
    with open(path, "rb") as key_file:
        return key_file.read()


def offsite_mac(row_hash):
    """Keyed hash of one row's hash. A plain SHA-256 of a few roles, ids and actions could be
    guessed by trying combinations; without the key this cannot."""
    return hmac.new(_audit_key(), row_hash.encode(), hashlib.sha256).hexdigest()


def mirror_event(row_id, timestamp, row_hash):
    """Copy the event to MongoDB: row number, time and keyed hash only (no action, user or
    target). If MongoDB is down, the SQLite row is still written: logging never stops the app."""
    try:
        mongo.get_mongo().security_events.insert_one(
            {"seq": row_id, "at": timestamp, "mac": offsite_mac(row_hash)})
    except (PyMongoError, RuntimeError):
        current_app.logger.warning("MongoDB unavailable: audit row %s not mirrored", row_id)


def verify_chain():
    """Recalculate every hash. Returns (True, None) or (False, id of the first bad row)."""
    prev_hash = GENESIS
    for row in db.query("casework", "SELECT * FROM audit_log ORDER BY id"):
        expected = _row_hash(prev_hash, row["timestamp"], row["actor_role"], row["actor_id"],
                             row["action"], row["target"])
        if row["prev_hash"] != prev_hash or row["hash"] != expected:
            return False, row["id"]
        prev_hash = row["hash"]
    return True, None


def verify_offsite():
    """Compare every SQLite hash with its MongoDB copy. Someone with file access could rebuild
    the whole SQLite chain, but not the copy in Atlas. Returns ("match" | "mismatch" |
    "unavailable", first bad row id or None)."""
    try:
        copies = {e["seq"]: e["mac"] for e in mongo.get_mongo().security_events.find({}, {"seq": 1, "mac": 1})}
    except (PyMongoError, RuntimeError):
        return "unavailable", None
    local = {row["id"]: row["hash"] for row in db.query("casework", "SELECT id, hash FROM audit_log")}
    for seq in sorted(copies):
        if seq not in local or not hmac.compare_digest(copies[seq], offsite_mac(local[seq])):
            return "mismatch", seq                     # changed, or removed from SQLite
    return "match", None


def recent_events(limit=200):
    return db.query("casework", "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))
