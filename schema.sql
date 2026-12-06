-- =============================================================================
-- schema.sql - Student Support Hub data model (COM7033)
--
-- Four SQLite files, one per role plus shared casework (segmentation, SR15):
-- if one file is copied, only that role's data is exposed (assume breach).
-- A line "-- @db <name>" starts the tables stored in <name>.db; db.py splits
-- this file on those markers and "flask --app app init-db" builds them all.
--
-- Defence in depth: the application validates every input first; the NOT NULL,
-- UNIQUE and CHECK constraints below are a second barrier inside the database.
-- All timestamps are ISO 8601 UTC text written by the server, never the user.
--
-- Data classification (SR24): everything about a person lives in these SQLite
-- files. Shared, non-personal data (help resources) lives in MongoDB Atlas,
-- handled by mongo.py; MongoDB has no schema file, so its rules are in code.
-- =============================================================================

-- @db students
-- Students register themselves; nothing here grants staff or admin rights.
CREATE TABLE IF NOT EXISTS students (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,                 -- Argon2id hash only, never the password (SR3)
    failed_logins INTEGER NOT NULL DEFAULT 0,    -- counts wrong passwords for lockout (SR5)
    locked_until  TEXT,                          -- set after 5 failures; NULL = not locked
    active        INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)), -- 0 = deactivated by the manager
    created_at    TEXT NOT NULL
);

-- @db advisers
-- Created only by the service manager (least privilege); one specialism each.
CREATE TABLE IF NOT EXISTS advisers (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    specialism    TEXT NOT NULL CHECK (specialism IN               -- allow-list: decides which
                  ('Academic', 'Financial', 'Wellbeing', 'Disability', 'Accommodation', 'Other')),  -- cases they may see (SR8)
    password_hash TEXT NOT NULL,                 -- Argon2id (SR3)
    failed_logins INTEGER NOT NULL DEFAULT 0,    -- lockout (SR5)
    locked_until  TEXT,
    active        INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),  -- 0 = deactivated: access ends
                                                                        -- on the next request (SR7)
    must_change_password INTEGER NOT NULL DEFAULT 1 CHECK (must_change_password IN (0, 1)),
                                                 -- 1 = still on the manager's temporary password:
                                                 -- must set their own at first login (SR23)
    temp_password_set_at TEXT,                   -- when the manager set it; it expires after 24 hours
                                                 -- unused (SR23); NULL once the adviser has their own
    totp_secret   TEXT,                          -- optional 2-step login (M8), stored encrypted
    totp_enabled  INTEGER NOT NULL DEFAULT 0 CHECK (totp_enabled IN (0, 1)),
    created_at    TEXT NOT NULL
);

-- @db admins
-- The service manager: created from the server terminal (flask create-admin),
-- never through the website.
CREATE TABLE IF NOT EXISTS admins (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,                 -- Argon2id (SR3)
    failed_logins INTEGER NOT NULL DEFAULT 0,    -- lockout (SR5)
    locked_until  TEXT,
    totp_secret   TEXT,                          -- 2-step login (M8), stored encrypted; REQUIRED for
                                                 -- the service manager before any admin page (SR20)
    totp_enabled  INTEGER NOT NULL DEFAULT 0 CHECK (totp_enabled IN (0, 1)),
    created_at    TEXT NOT NULL
);

-- @db casework
-- Support requests. student_id and adviser_id point into other files, which
-- SQLite cannot enforce as foreign keys, so the application checks them before
-- every write (a deliberate trade-off of per-role segmentation).
CREATE TABLE IF NOT EXISTS cases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL,                -- owner: students.id (checked in code, SR8)
    adviser_id  INTEGER,                         -- NULL = unassigned; advisers.id (checked in code)
    category    TEXT NOT NULL CHECK (category IN
                ('Academic', 'Financial', 'Wellbeing', 'Disability', 'Accommodation', 'Other')),
    title       TEXT NOT NULL,
    description TEXT NOT NULL,                   -- special category data: Fernet-encrypted (SR12)
    status      TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'In progress', 'Closed')),
    priority    TEXT NOT NULL DEFAULT 'Normal' CHECK (priority IN ('Low', 'Normal', 'High', 'Urgent')),
    archived    INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1)),  -- 1 = withdrawn (soft delete, SR22)
    created_at  TEXT NOT NULL,
    updated_at  TEXT,
    closed_at   TEXT,                            -- starts the retention period (purge, SR22)
    archived_at TEXT
);

-- Replies between student and adviser, plus advisers' internal notes.
CREATE TABLE IF NOT EXISTS case_notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id     INTEGER NOT NULL REFERENCES cases(id),   -- same file: a real foreign key
    author_role TEXT NOT NULL CHECK (author_role IN ('student', 'adviser')),
    author_id   INTEGER NOT NULL,
    body        TEXT NOT NULL,                   -- Fernet-encrypted (SR12)
    is_internal INTEGER NOT NULL DEFAULT 0 CHECK (is_internal IN (0, 1)),  -- 1 = staff only, never
                                                                           -- shown to students (SR9)
    created_at  TEXT NOT NULL
);

-- Tamper-evident audit trail (SR10, accountability / non-repudiation).
-- Each row stores the SHA-256 hash of the row before it, so changing or
-- removing any past row breaks every hash after it.
CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp  TEXT NOT NULL,
    actor_role TEXT,                             -- NULL for system actions and failed logins
    actor_id   INTEGER,
    action     TEXT NOT NULL,                    -- e.g. login, case_created, adviser_deactivated
    target     TEXT NOT NULL DEFAULT '',         -- what it acted on, e.g. case:7 (never case text)
    prev_hash  TEXT NOT NULL,                    -- hash of the previous row ("GENESIS" for the first)
    hash       TEXT NOT NULL                     -- SHA-256 of this row + prev_hash
);

-- Append-only, enforced by the database itself: any UPDATE or DELETE on
-- audit_log is aborted, whichever program or tool attempts it.
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;

CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
