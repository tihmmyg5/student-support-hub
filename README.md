# Student Support Hub

A secure web application for the Student Support Service at Leeds Trinity University, built for **COM7033 Secure
Software Development** with Python and Flask, following the Secure Software Development Lifecycle (SSDLC) and
Zero Trust ("never trust, always verify").

- **Students** ask for help, follow their requests on a personal dashboard and message their adviser.
- **Advisers** take requests from the queue for their specialism, reply, keep internal notes and set status and priority.
- **The service manager** runs the service from a one-page dashboard: adviser and student accounts, statistics with
  small numbers hidden, a tamper-evident audit log and the public Help page, **without ever reading a request**.

Support requests can contain health and disability details (special category data under UK GDPR Art. 9) as well
as confidential financial details, so every feature comes with its controls: encryption at rest, need-to-know
access, two-factor login for the manager and a hash-chained audit log with an off-site copy.

> **Authorship:** this README was drafted with the help of Claude (Anthropic) and edited by me. How I used AI is
> described in `docs/ai-statement.md` and recorded in `docs/ai-use-log.md`.

## Contents
[How this submission meets the brief](#how-this-submission-meets-the-brief) ·
[Features](#features) · [Set up and run](#set-up-and-run) · [User guide](#user-guide) ·
[Architecture](#architecture) · [Security considerations](#security-considerations) · [Testing](#testing) ·
[Project structure](#project-structure) · [Documentation](#documentation) · [AI use](#ai-use)

## How this submission meets the brief

| Brief item | Where to find it |
|---|---|
| **Deliverable 1:** the application | The repository root (`app.py` and the modules in [Project structure](#project-structure)) |
| Documentation and project files | `docs/` (table in [Documentation](#documentation)) and `docs/architecture.drawio` |
| Commit history showing development and version control | GitHub history: feature branches, pull requests to `develop` and `main`, tags `v0.1.0`–`v1.0.1`; explained in `docs/06-development-process.md` |
| AI use statement | `docs/ai-statement.md`, with the session log `docs/ai-use-log.md` and evidence `docs/ai-evidence/` |
| **Deliverable 2:** zipped artefact | Built with `git archive` from tag `v1.0.1`, so keys and databases are never included |
| Functional and security requirement specifications | `docs/01-business-and-functional-requirements.md`, `docs/02-security-requirements.md` |
| STRIDE threat modelling and trust boundaries | `docs/03-threat-model.md` |
| Traceability: scenario → business needs → threats → mitigations | `docs/04-traceability.md` |
| Functionality and security tests | `tests/` (100 automated tests), `docs/test-plan.md`, OWASP ZAP report in `docs/zap/` |
| Residual risks, trade-offs and justified decisions | `docs/05-evaluation.md` |
| Third-party security solutions with rationale | `docs/02-security-requirements.md` section 2.5 |
| Branching strategy and iterative development | `docs/06-development-process.md` |
| Deployment guide (secure server and database set-up) | `docs/08-deployment-guide.md` |
| **LO1** Secure programming concepts and techniques | SR1–SR24 and their code ([Security considerations](#security-considerations), `docs/02`) |
| **LO2** Manipulating and analysing data with libraries | pandas statistics with small-number suppression, SQL aggregation for dashboards (`docs/07-data-and-ethics.md` 7.1) |
| **LO3** Ethical, secure and professional development | `docs/07-data-and-ethics.md` 7.2–7.3, UK GDPR in `docs/05-evaluation.md` 5.7 |
| **LO4** A technical solution to a complex problem | Three roles, need-to-know access, encryption, two-factor login and a tamper-evident audit log working together (`docs/03`, `test_end_to_end_support_journey`) |
| Complete: all SSDLC stages | `docs/06-development-process.md` 6.1 |
| Secure | `docs/02`, `docs/03`, [Security considerations](#security-considerations) |
| Well-justified | Reasons beside each decision: `docs/02` 2.1 and 2.5, `docs/05` 5.4 |
| Critical | `docs/05-evaluation.md`: residual risk register, limitations, future work, reflection |
| Professional | This README, the documents, the commit history and `docs/test-plan.md` |

## Features
| Area | What it does | Key controls |
|---|---|---|
| Accounts | Student registration, login, logout, password change; advisers created by the manager | Argon2id, NIST SP 800-63B password policy with a 20,000-entry blocklist, lockout after 5 failures, rate limits, same message for every failure |
| Two-factor login | Authenticator app (TOTP) with a QR code or a copyable key; required for the manager, optional for advisers | Secret encrypted at rest, QR code drawn on the server, code attempts rate-limited |
| Requests | Create, view, edit (until an adviser takes it), reply, withdraw with a confirmation question | Ownership checks (IDOR), server-side allow-lists, Fernet encryption, CSRF |
| Casework | Specialism queue, take a case, replies, internal notes, status and priority | Need-to-know by specialism and assignment, race-safe assignment, internal notes never shown to students |
| Management | Dashboard of cases, people and security checks; adviser and student accounts; statistics; audit log; help resources | Metadata only, temporary passwords shown once and expiring after 24 hours, deactivate instead of delete, small counts shown as "<3" |
| Dashboards | One page per role with the important numbers and links | Every query limited to the logged-in user's own data |
| Help page | Public support links from MongoDB Atlas | No personal data in the cloud, https links only, NoSQL-injection guard |

## Set up and run

Requirements: Python 3.12, a MongoDB Atlas cluster (optional: the app works without it, see NFR3).

```bash
conda activate msc-coursework                 # or any Python 3.12 virtual environment
pip install -r requirements.txt               # exact, pinned versions
flask --app app init-db                       # builds (or upgrades) the 4 SQLite files in instance/development/
```

Set the MongoDB connection string **without it appearing on screen or in your shell history** (zsh):

```bash
read -s "MONGODB_URI?Paste Atlas URI: "
export MONGODB_URI
```

Then:

```bash
flask --app app seed-resources                # four starter help links in MongoDB Atlas (once)
flask --app app create-admin                  # the service manager account
python app.py                                 # https://127.0.0.1:5001 (self-signed certificate, development only)
```

At the manager's first login the app asks for two-factor login to be set up: scan the QR code with Microsoft or
Google Authenticator (or copy the key), then type the 6-digit code.

**Checks** (the same three run on GitHub Actions for every push and pull request):

```bash
python -m pytest -v                           # 100 automated tests
bandit -r . -x ./tests                        # static security scan of the code (SAST)
pip-audit -r requirements.txt                 # known vulnerabilities in the packages (SCA)
```

**Retention:** `flask --app app purge-closed --days 365` deletes closed and withdrawn requests older than the
retention period (UK GDPR storage limitation).

**Production:** set `STUDENTHUB_ENV=production`, `STUDENTHUB_SECRET_KEY`, `STUDENTHUB_FERNET_KEY`,
`STUDENTHUB_AUDIT_KEY` and `MONGODB_URI`. Production data is kept in `instance/production/` (created the first time the app runs in production) and never mixes with
development data; the app refuses to start without a session key or a MongoDB URI. Run it behind a production
server (Gunicorn and Nginx with a real certificate), not `app.run()`.

## User guide

| Role | How they get an account | What they can do |
|---|---|---|
| Student | Registers at `/register` | Dashboard of their own requests and three help links; create, view, edit (until an adviser takes it) and withdraw their requests; message their adviser |
| Adviser | Created by the manager with a random temporary password, replaced at first login | Workload dashboard; the queue for their specialism; take a case; reply; internal notes; status and priority; optional two-factor login |
| Service manager | `flask --app app create-admin` | One-page dashboard (cases, people, audit chain, off-site copy, failed logins, cases by category, recent activity); create, edit, deactivate and reactivate advisers (temporary password with a Copy button); deactivate and reactivate students; statistics; audit log; help resources |
| Anyone | No account needed | The Help page (`/resources`), filtered by category |

## Architecture

```
Browser ──HTTPS──► Security baseline (Talisman headers + CSP, CSRF, rate limits, 1 MB limit)
                   └► Flask-Login + two-factor + role_required (deny by default)
                      └► Blueprints: auth · mfa · cases · adviser · admin · resources · errors
                         └► Services: crypto (Fernet) · audit (hash chain + HMAC) · stats (pandas) · dashboards
                            ├► db.py ──► SQLite: students.db · advisers.db · admins.db · casework.db   (personal data)
                            └► mongo.py ──TLS──► MongoDB Atlas: resources · security_events           (public / pseudonymised)
```

Storage is split by sensitivity (data classification, SR24): everything about a person stays in SQLite on the
server, one file per role; MongoDB Atlas holds only public help links and, for each audit row, a row number, a
time and an HMAC-SHA256 keyed hash (no action, user or target). Diagrams: `docs/architecture.drawio` and the data
flow diagram in `docs/03-threat-model.md`.

## Security considerations

| Threat (OWASP Top 10 2021) | Control | Where | Residual risk |
|---|---|---|---|
| Broken access control / IDOR (A01) | Deny-by-default roles, ownership and need-to-know checks on every route | `security.py`, `models.py`, `cases.py`, `adviser.py` | Low |
| Sensitive data exposure (A02) | Fernet encryption of requests, notes and two-factor secrets; HTTPS + HSTS; separate database per role | `crypto.py`, `security.py`, `schema.sql` | Medium: key beside the data in development (R4) |
| SQL and NoSQL injection (A03) | `?` placeholders only; `$` operators and non-text refused | `db.py`, `mongo.py` | Low |
| XSS (A03) | Jinja auto-escaping; strict CSP with no inline script | templates, `security.py` | Low |
| Insecure design (A04) | Threat model before code; pull model for cases; manager never reads text | `docs/03-threat-model.md` | Low |
| Security misconfiguration (A05) | Debug off, generic errors, secrets from the environment, security headers | `app.py`, `errors.py` | Low |
| Vulnerable components (A06) | Pinned versions, pip-audit on every push | CI | Supply chain (R21) |
| Authentication failures (A07) | Argon2id, NIST policy, lockout, rate limits, generic messages, two-factor login, 20-minute idle timeout | `auth.py`, `mfa.py` | Medium: two-factor optional for advisers (R3) |
| Integrity failures (A08) | CSRF tokens; Fernet integrity check; CI before merge | `extensions.py`, `crypto.py` | Low |
| Logging failures (A09) | Append-only, hash-chained audit log with an off-site HMAC copy and integrity checks on the dashboard | `audit.py`, `schema.sql` | Low unless the audit key is stolen too (R10) |
| Denial of service | Rate limits, 1 MB request limit, field-length limits | `extensions.py`, `security.py` | High for a distributed attack (R1) |

The full list of 24 security requirements, 30 threats and 24 residual risks is in `docs/`.

## Testing

**100 automated tests** (unit, integration, system, end-to-end, security, reliability and accessibility), Bandit
with no issues and pip-audit with no known vulnerabilities, all run in CI; manual user acceptance tests for every
role and an OWASP ZAP scan. Details and results: `docs/test-plan.md`.

## Project structure

```
app.py              Flask app, configuration, dashboard route, purge-closed command
auth.py             registration, login, lockout, sessions, password change, create-admin
mfa.py              two-factor login (TOTP, QR code, rate-limited codes)
cases.py            student requests (CRUD, ownership checks)
adviser.py          adviser queue and casework (need-to-know)
admin.py            service manager pages
resources.py        public Help page and its management
dashboards.py       student and adviser dashboard data
security.py         headers, CSP, CSRF, rate limits, role_required
extensions.py       the security libraries' shared objects (CSRF, Talisman, Limiter, Flask-Login)
errors.py           friendly error pages, no internal details
models.py           deny-by-default role classes
crypto.py           Fernet encryption at rest
audit.py            hash-chained audit log and off-site HMAC copy
stats.py            statistics with small-number suppression (pandas)
db.py / mongo.py    the only modules that open connections to SQLite / MongoDB
schema.sql          tables, CHECK constraints and append-only triggers
common_passwords.txt  20,000 common passwords refused at registration (SecLists)
requirements.txt    pinned package versions (scanned by pip-audit)
.github/workflows/ci.yml  CI: tests, Bandit and pip-audit on every push
templates/ static/  pages, CSS and the three CSP-allowed scripts
tests/              100 automated tests
docs/               requirements, security requirements, threat model, traceability, evaluation,
                    development process, data and ethics, deployment guide, test plan, AI use```
```


## Documentation

| File | Contents |
|---|---|
| `docs/01-business-and-functional-requirements.md` | Scenario, business goal and objectives, stakeholders, request lifecycle, functional requirements by role, business rules, CRUD matrix |
| `docs/02-security-requirements.md` | Data classification, misuse cases, SR1–SR24 and the third-party security components |
| `docs/03-threat-model.md` | Data flow diagram, trust boundaries TB0–TB3, risk rating, STRIDE threats T1–T30 |
| `docs/04-traceability.md` | Scenario → business need → threat → SR → code → test → commit |
| `docs/05-evaluation.md` | Results, testing evaluation, residual risk register, trade-offs, scalability, compliance, future work, reflection |
| `docs/06-development-process.md` | Secure SDLC phases, branching strategy, milestones, commit conventions, CI |
| `docs/07-data-and-ethics.md` | How the app manipulates and analyses data (pandas, SQL), ethical considerations and professional practice |
| `docs/08-deployment-guide.md` | Secure server and database set-up, secrets, operations, code changes needed before production |
| `docs/test-plan.md` | All tests by type, user acceptance testing, OWASP ZAP results |
| `docs/architecture.drawio` | Architecture and DevSecOps diagrams |
| `docs/zap/` | OWASP ZAP report |
| `docs/ai-statement.md`, `docs/ai-use-log.md`, `docs/ai-evidence/` | Generative AI use statement, session log and evidence |

## AI use

I used Claude (Anthropic) as a tutor and coding assistant. What I asked, what it produced and what I did myself
is recorded for every session in `docs/ai-use-log.md`; the statement is in `docs/ai-statement.md`.
