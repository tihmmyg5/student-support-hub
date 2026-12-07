# 2. Data classification and security requirements

> **Authorship:** drafted with the help of Claude (Anthropic) from my design decisions, my code and my AI use
> log, then checked against the code at `v1.0.0` and edited by me. See `ai-statement.md`.

**Contents:** 2.1 Data classification · 2.2 How the requirements were derived · 2.3 Misuse cases · 2.4 Security
requirements SR1–SR24 · 2.5 Third-party security components and why I chose them

## 2.1 Data classification (why some data is in SQLite and some in MongoDB)

| Level | Data | C / I / A need | Where it is stored | Protection |
|---|---|---|---|---|
| **Restricted** (special category, UK GDPR Art. 9) | Request descriptions, replies, internal notes | High / High / Medium | `casework.db` (SQLite, on the server) | Fernet encryption at rest, need-to-know, audit |
| **Confidential** (personal data) | Names, emails, usernames, password hashes, lockout data, two-factor secrets | High / High / Medium | `students.db`, `advisers.db`, `admins.db`: one SQLite file per role | Argon2id hashes, encrypted TOTP secret, deny by default |
| **Internal** | Audit log, statistics, request metadata (category, status, dates) | Medium / **High** / Medium | `casework.db`; a pseudonymised copy of each audit row in MongoDB | Append-only triggers, hash chain, off-site HMAC copy, small-count suppression |
| **Public** | Help resources (title, category, https link, summary) | Low / Medium / Medium | MongoDB Atlas (cloud) | Only the manager can change them (audited); https links only; NoSQL-injection guard |

**Decision:** two databases, split by sensitivity. I had been thinking about separating sensitive and shared data
for some time, and the lecture on data classification strengthened my decision to make this change to the app. I
did not want any personal data to leave the server, so everything about a person stays in SQLite files that only
the application can open, while the cloud database holds only what could be published anyway (help links) and a
keyed hash of each audit row. The HMAC copy contains no action, user or target, only a row number, a time and a
keyed hash, so it is pseudonymised (UK GDPR Art. 4(5)): without the key, which never leaves the server, it cannot
be read or guessed. My first design stored the action with a plain SHA-256 hash; I changed it when I realised a
plain hash of a small set of possible values could be guessed by trying them all.

## 2.2 How the security requirements were derived

Each SR starts from a business need (BO/FR in `01-business-and-functional-requirements.md`), meets a threat (`03-threat-model.md`) and is
checked by a test (`04-traceability.md`). I used five techniques:

1. **Misuse cases** (2.3): for each main use case I asked "how would someone abuse this?"
2. **STRIDE threat modelling** against the data flow diagram and its trust boundaries (`03-threat-model.md`).
3. **Data classification** (2.1): the level of the data decides how strongly it is protected and where it lives.
4. **Standards and guidance:** OWASP Top 10 (2021), OWASP ASVS 4.0, OWASP Cheat Sheets (password storage, session
   management, CSRF), NIST SP 800-63B (authentication), UK GDPR / Data Protection Act 2018, NCSC guidance.
5. **Testing feedback:** demonstrations and tests that exposed gaps led to new or stronger SRs (for example the
   race between two advisers, SR10, and the account-switching logout, SR6).

## 2.3 Misuse cases

| ID | Use case | Misuse case ("as an attacker I want to…") | Threat | Countered by |
|---|---|---|---|---|
| MC1 | Log in | …try thousands of passwords against a student account | T1 | SR3, SR5, SR19 |
| MC2 | Log in | …find out which usernames exist from the error message or the response time | T2 | SR5 |
| MC3 | Log in (manager) | …use a phished manager password to take over every adviser account | T3 | SR20, SR23 |
| MC4 | View a request | …change the number in `/cases/7` to read someone else's request | T12 | SR8 |
| MC5 | Adviser queue | …as an adviser, read requests outside my specialism or change a colleague's case | T13 | SR8 |
| MC6 | Submit a request | …put `<script>` or SQL into the title or description | T6, T17 | SR1, SR2, SR11 |
| MC7 | Any form | …make a logged-in student's browser submit a form from my website | T7 | SR4, SR6 |
| MC8 | Audit log | …as an insider with file access, delete or rewrite the rows that show what I did | T11 | SR10 |
| MC9 | Database | …copy the database file or a backup and read it | T15 | SR12, SR13, SR15 |
| MC10 | Statistics | …use a count of 1 to identify which student has a disability request | T18 | SR18 |
| MC11 | Help page | …inject a MongoDB operator such as `{"$ne": ""}` | T9 | SR24 |
| MC12 | Two-factor login | …guess the 6-digit code once I know the password | T3 | SR19, SR20 |

## 2.4 Security requirements

| SR | Requirement | Derived from (need → threat) | Technique / standard | Implemented in |
|---|---|---|---|---|
| SR1 | All SQL uses parameterised queries; only `db.py` opens the SQLite files | BO3 → SQL injection (T6) | OWASP A03 Injection | `db.py`, every module |
| SR2 | All input is validated on the server against allow-lists (category, status, priority, specialism, lengths, email format, 6-digit code) | BO3 → malformed or malicious input | OWASP ASVS V5 | `cases.py` case_problems, `auth.py` account_problems, `adviser.py` status, `mfa.py` code_is_valid; `schema.sql` CHECK constraints as a second barrier |
| SR3 | Passwords follow NIST SP 800-63B (12–128 characters, passphrases welcome, 20,000-entry common-password blocklist, no composition rules or forced expiry, Show/Hide button) and are stored only as Argon2id hashes | FR1, FR2 → guessing, database theft (T1, T15) | NIST SP 800-63B; OWASP Password Storage | `auth.py` password_problems, hash_password; `common_passwords.txt` |
| SR4 | Every state-changing request is a POST with a CSRF token | FR4–FR24 → cross-site request forgery (T7) | OWASP CSRF Prevention | Flask-WTF (`extensions.py`, `security.py`) |
| SR5 | Accounts lock for 15 minutes after 5 failed logins; every failure shows the same message; unknown usernames and deactivated accounts take as long as a wrong password (dummy hash) | FR2 → brute force, user enumeration (T1, T2) | NIST SP 800-63B throttling; OWASP Authentication | `auth.py` login, record_failed_login, is_locked |
| SR6 | Sessions: a new session at every login (logging in as someone else first ends and records the old session), Secure + HttpOnly + SameSite cookie, 20-minute idle timeout, no "remember me" | FR2 → hijacking, fixation, shared PCs (T4) | OWASP Session Management | `app.py` config; `auth.py` end_current_session, start_session |
| SR7 | Role-based access control, deny by default | BO3 → elevation of privilege (T23) | Least privilege; Zero Trust | `security.py` role_required; `models.py` (base class denies every case) |
| SR8 | Ownership and need-to-know: students see only their own requests; advisers see only their specialism's queue and the requests they took | BO3 → IDOR, over-sharing (T8, T12, T13) | OWASP A01 Broken Access Control | `cases.py` own_case_or_403; `adviser.py` adviser_case_or_403; `models.py` can_view_case, can_change_case |
| SR9 | Internal adviser notes are never sent to students | FR12 → information disclosure (T14) | Need-to-know | `cases.py` list_notes |
| SR10 | Tamper-evident, append-only audit log: SHA-256 hash chain, database triggers that refuse UPDATE and DELETE, and an off-site HMAC copy of each row | BO4 → repudiation, log tampering (T11) | OWASP A09 Logging and Monitoring | `audit.py`, `schema.sql` triggers |
| SR11 | Security headers (strict CSP with no inline script, frame-ancestors none / X-Frame-Options DENY, nosniff, Referrer-Policy same-origin), generic error pages, debug off, 1 MB request limit, `Cache-Control: no-store`, no storage details on screen | All → XSS, clickjacking, information disclosure, resource exhaustion (T16, T17, T21) | OWASP Secure Headers; CWE-209 | `security.py`, `errors.py`, `app.py`; `static/*.js` |
| SR12 | Request text, replies, notes and two-factor secrets are encrypted at rest | BO3 → database or backup theft (T10, T15) | Fernet (AES-128-CBC + HMAC-SHA256); UK GDPR Art. 32 | `crypto.py` |
| SR13 | Secrets (session key, encryption key, audit key, MongoDB URI) come from environment variables or `instance/<env>/`, never from the code or Git | All → secret leakage (T20) | OWASP A05; twelve-factor configuration | `app.py`, `crypto.py`, `audit.py`, `.gitignore` |
| SR14 | Static analysis (Bandit) and dependency scanning (pip-audit) run in CI on every push; package versions are pinned | All → insecure code, vulnerable packages (T25) | Shift-left security; OWASP A06 | `.github/workflows/ci.yml`, `requirements.txt` |
| SR15 | A separate SQLite database per role, plus one for casework; a login reads only the chosen role's file | BO3 → one breach exposing everyone (T15) | Compartmentalisation | `schema.sql` `-- @db`, `db.py`, `auth.py` find_account |
| SR16 | HTTPS only, with HSTS (one year) | FR2 → eavesdropping, man-in-the-middle (T4) | OWASP Transport Layer Security | Flask-Talisman (`security.py`) |
| SR17 | Development and production data, keys and settings are kept apart; production refuses to start without its session key and MongoDB URI | All → test data mixing with real data | SSDLC environments; fail closed | `app.py` |
| SR18 | Statistics hide counts under 3 and count only active requests | BO5 → re-identification from small numbers (T18) | Statistical disclosure control | `stats.py` |
| SR19 | Rate limits per IP: 300 requests/min overall, login 10/min, registration 5/min, two-factor code 10/min | FR1, FR2, FR23 → brute force, flooding (T1, T3, T21) | OWASP Automated Threats | `extensions.py`, `auth.py`, `mfa.py` |
| SR20 | Two-factor login (TOTP, RFC 6238): required for the service manager, optional for advisers; QR code made on the server; secret encrypted | FR23 → stolen or phished staff password (T3) | NIST SP 800-63B AAL2 | `mfa.py` |
| SR21 | `main` changes only through a pull request from `develop` after CI passes; every milestone is tagged | NFR4 → untested code in a release (T25) | Secure SDLC change control | GitHub process (`06-development-process.md`); not technically enforceable on a free private repository |
| SR22 | Soft delete and retention: requests are withdrawn and accounts deactivated, not erased; closed requests are purged after a retention period; a deactivated account loses access on its next click | BO4 + UK GDPR storage limitation, Art. 5(1)(e) (T24) | Data retention policy | `cases.py` archive, `admin.py` toggle_adviser / toggle_student, `models.py` is_active, `app.py` purge-closed |
| SR23 | Adviser accounts start with a random temporary password, shown once (never stored in the cookie), that must be replaced and expires after 24 hours | FR16 → weak or reused staff passwords; the manager knowing them (T5) | NIST SP 800-63B; Python `secrets` | `auth.py` generate_temporary_password, temporary_password_expired; `admin.py` |
| SR24 | Data classification: personal data stays in SQLite; MongoDB holds only public resources and a pseudonymised audit copy; text only, `$` operators refused, https links only, ObjectId checked | BO3, BO6 → cloud exposure, NoSQL injection (T9, T19) | UK GDPR Art. 4(5), 25 | `mongo.py`, `resources.py`, `audit.py` |

## 2.5 Third-party security components and why I chose them

I used well-tested libraries for security-critical work instead of writing my own, because hand-made security
code is a common source of vulnerabilities. Every version is pinned and scanned by pip-audit (SR14).

| Component | Purpose | Why this one | Alternative considered |
|---|---|---|---|
| **argon2-cffi** (Argon2id) | Password hashing | Winner of the Password Hashing Competition; memory-hard, so GPU guessing is expensive; first choice in the OWASP Password Storage Cheat Sheet | bcrypt (older, 72-byte limit), PBKDF2 (not memory-hard) |
| **cryptography** (Fernet) | Encryption at rest | Authenticated encryption: AES plus an HMAC, so changed ciphertext is detected, not silently decrypted | Raw AES (easy to misuse: modes, IVs, no integrity) |
| **Flask-Login** | Who is logged in | Re-checks `is_active` on every request, so deactivation is immediate | Hand-made session handling |
| **Flask-WTF** CSRFProtect | CSRF tokens | Signed tokens plus a same-origin Referer check on HTTPS | SameSite cookies alone (not enough for older browsers) |
| **Flask-Talisman** | HTTPS, HSTS, CSP, frame and referrer headers | One place for every security header | Setting headers by hand on each response |
| **Flask-Limiter** | Rate limits | Per-route limits with a shared store that can move to Redis | A hand-made counter |
| **pyotp** | Two-factor codes (TOTP, RFC 6238) | Works with Microsoft and Google Authenticator; no SMS (SIM-swap risk) | SMS codes (NIST "restricted"), email codes |
| **segno** | QR code for two-factor setup | Pure Python, draws the QR code on the server as an inline image, so the secret is never sent to an outside QR service and the CSP stays strict | A third-party QR web service (would see the secret) |
| **pymongo** + MongoDB Atlas | Public help resources, off-site audit copy | Managed cloud database with TLS, a least-privilege user and an IP allow-list; keeps the audit copy away from the server | A second SQLite file on the same server (not off-site) |
| **pandas** | Statistics | A crosstab of category × status in one line, then suppression of small numbers | Hand-made counting loops |
| **Bandit**, **pip-audit** | SAST and dependency scanning in CI | Free, Python-specific, run on every push | Manual review only |
| **OWASP ZAP** | DAST (dynamic scan of the running app) | Industry-standard open-source scanner | Commercial scanners |

## 2.6 The scenario's dataset: business value, access and sensitivity

The scenario lists example attributes and asks for them to be used to reason about business value, access control
and sensitivity, not only as a schema. This is how each one is handled.

| Scenario attribute | Business value | In my app | Sensitivity | Who can see it | Protection |
|---|---|---|---|---|---|
| Student ID | Links a request to its owner | `students.id` (internal number) plus a chosen `username` | Confidential | The student; the manager (accounts list) | Deny by default; ownership check (SR7, SR8) |
| Student Name | Lets the adviser address the student | `students.full_name` | Confidential | The student; the assigned adviser (name only, never email); the manager | Need-to-know (SR8) |
| Course | Context for academic requests; demand per course | **Not stored** (see note) | Confidential | — | Data minimisation |
| Support Request ID | Reference for student and staff | `cases.id` | Internal | Owner; advisers by need-to-know; the manager in counts | Ownership check (SR8) |
| Support Category | Routes the request to the right specialism; statistics | `cases.category`, allow-list | **Restricted when linked to a person** (e.g. "Disability" reveals a disability) | Owner; advisers of that specialism; the manager only as counts | Allow-list (SR2); small counts hidden (SR18) |
| Support Request Description | The problem itself | `cases.description` | **Restricted** (UK GDPR Art. 9) | Owner; advisers by need-to-know; **never** the manager | Fernet encryption (SR12); need-to-know (SR8) |
| Submission Date | Shows waiting time; first-come queue | `cases.created_at` (UTC) | Internal | Owner; advisers; the manager in counts | — |
| Case Status | Progress for the student; workload for staff | `cases.status` + `archived` (see note) | Internal | Owner; advisers; the manager in counts | Allow-list (SR2); only the assigned adviser changes it (SR8) |
| Internal Staff Notes | Staff can record judgements the student should not see | `case_notes` with `is_internal = 1` | **Restricted** | **Only the assigned adviser** | Encryption (SR12); filtered on the server (SR9) |
| Last Updated Date | Sorts dashboards; shows activity | `cases.updated_at` (UTC) | Internal | Owner; advisers | — |
| Assigned Support | Accountability: who owns the case | `cases.adviser_id` | Internal | Owner (through the status); advisers; the manager in counts | Race-safe assignment (SR10) |

**Attributes I added** because the business needed them: a short `title` and a `priority` (set by the adviser);
`closed_at` and `archived_at` for the retention period (SR22); account security fields (`password_hash`,
`failed_logins`, `locked_until`, `active`, `must_change_password`, two-factor fields); and the audit log, which
records who did what and when (SR10).

**Where my app differs from the scenario's example, and why:**

- **Case status.** The scenario's example statuses are *New, In Progress, Awaiting Student, Closed*. My app uses
  *Open* (= New), *In progress* and *Closed*, plus *Withdrawn* (archived) when a student withdraws a request.
  *Awaiting Student* is not a separate status: the adviser's reply appears in the student's request and the case
  stays *In progress*.  This was deliberate: I kept three statuses because the adviser's reply already appears in the student's
  request, so the student can see when the next step is theirs, and fewer statuses keep the workflow simple for
  advisers and the queue and dashboard counts easy to read. A separate "Awaiting Student" status would make the
  student's next step more visible, so adding it is future work (R23).*
- **Course.** Not collected. It would let the manager see demand per course, but combined with a category such as
  Disability in a small course it raises the risk of identifying a student, so I kept to data minimisation
  (UK GDPR Art. 5(1)(c)). If added later, statistics by course would need the same small-number suppression (R23).
