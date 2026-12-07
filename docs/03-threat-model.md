# 3. Threat model: data flow, trust boundaries and STRIDE

> **Authorship:** drafted with the help of Claude (Anthropic) from my design, my architecture diagram and my code,
> then checked against the code at `v1.0.0` and edited by me. See `ai-statement.md`. The full diagram is
> `docs/architecture.drawio` (page 1 "Architecture v2", page 2 "DevSecOps workflow").

**Contents:** 3.1 Data flow diagram · 3.2 Trust boundaries · 3.3 Risk rating method · 3.4 STRIDE threats and
mitigations · 3.5 Threats found during testing

## 3.1 Data flow diagram (level 1)

```mermaid
flowchart LR
  S([Student]) -- "TB1: internet, HTTPS" --> W
  A([Adviser]) -- TB1 --> W
  M([Service manager]) -- TB1 --> W
  P([Anyone: Help page]) -- TB1 --> W
  subgraph SERVER["Flask application (server): every request is checked (Zero Trust)"]
    W["Security baseline<br/>Talisman headers, CSRF, rate limits, 1 MB"] --> L["Flask-Login + 2-factor<br/>role_required (deny by default)"]
    L --> B["Blueprints: auth, mfa, cases, adviser,<br/>admin, resources, errors, dashboards"]
    B --> C["Services: crypto.py, audit.py, stats.py"]
  end
  subgraph DATA["TB2: SQLite files on the server (only db.py, ? placeholders)"]
    D1[(students.db)]
    D2[(advisers.db)]
    D3[(admins.db)]
    D4[("casework.db<br/>cases, notes, audit_log")]
  end
  subgraph SECRETS["TB3: secrets (environment or instance/&lt;env&gt;/)"]
    K[["session key, secret.key (Fernet),<br/>audit.key (HMAC), MONGODB_URI"]]
  end
  subgraph CLOUD["TB2: MongoDB Atlas (only mongo.py, no $ operators)"]
    R[(resources: public)]
    E[("security_events:<br/>row number, time, HMAC only")]
  end
  C --> D1 & D2 & D3 & D4
  C -. reads keys .-> K
  C -- "TLS, least-privilege user, IP allow-list" --> R & E
  subgraph DEV["TB0: developer and repository"]
    G["GitHub repository + Actions:<br/>pytest, Bandit, pip-audit; PRs to develop and main"]
  end
    G -. "code only" .-> SERVER
```

**Main data flows:** (1) a student submits a request: the text crosses TB1, is validated, encrypted and stored in
`casework.db`; (2) an adviser reads it: the need-to-know check runs, then the text is decrypted for that adviser
only; (3) the manager's dashboard reads counts and audit metadata, never text; (4) each audit row is written to
SQLite and a keyed hash of it is sent to Atlas; (5) the Help page reads public links from Atlas.

## 3.2 Trust boundaries

| TB | Boundary | What crosses it | Why it is a boundary | Controls (SR) |
|---|---|---|---|---|
| TB0 | Developer ↔ repository (GitHub, CI) | Source code, packages, workflow files | Secrets or vulnerable code could be published; untested code could reach `main` | `.gitignore` for keys, databases and `instance/` (SR13); Bandit and pip-audit on every push (SR14); pinned versions; PR-only route to `main` after green CI (SR21) |
| TB1 | Browser ↔ server (internet) | Login details, two-factor codes, request text, session cookie | Anyone can send anything, and a logged-in user must still be checked on every request (Zero Trust) | HTTPS + HSTS (SR16); CSRF (SR4); headers and CSP (SR11); rate limits and 1 MB limit (SR19, SR11); server-side validation (SR2); Argon2id + lockout (SR3, SR5); session rules (SR6); deny by default (SR7); need-to-know (SR8, SR9); two-factor login (SR20) |
| TB2 | Application ↔ data stores (SQLite on the server; MongoDB Atlas in the cloud) | SQL queries, encrypted text, public resources, HMAC audit copies | Whoever reaches the files or the cloud database reaches the data; Atlas is run by a third party | Only `db.py` opens SQLite, `?` placeholders only (SR1); encryption at rest (SR12); one file per role (SR15); append-only triggers (SR10); only `mongo.py` reaches Atlas, `$` operators refused, no personal data, least-privilege Atlas user, IP allow-list (SR24) |
| TB3 | Application ↔ secrets | Session key, Fernet key, audit key, `MONGODB_URI` | A leaked key unlocks the data, the audit copy or the cloud database | Keys only from environment variables or `instance/<env>/` with file permission 600, never in code or Git (SR13); development and production kept apart; production refuses to start without its session key and URI (SR17) |

## 3.3 Risk rating method

Each threat is rated **before** controls (inherent) and **after** them (residual), as Likelihood × Impact on a
1–3 scale (1 low, 2 medium, 3 high). Score 1–2 = **Low**, 3–4 = **Medium**, 6–9 = **High**. Impact is high when
special category data, a staff account or the audit trail is affected. Residual risks rated Medium or higher are
discussed in `05-evaluation.md`.

## 3.4 STRIDE threats and mitigations

| ID | STRIDE | Threat (misuse case) | TB | Inherent | Mitigation | SR | Residual | Test evidence |
|---|---|---|---|---|---|---|---|---|
| T1 | Spoofing | Guessing a student's password (MC1) | TB1 | 3×3 High | Argon2id, NIST policy and blocklist, lockout 5 / 15 min, login 10/min | SR3, SR5, SR19 | 1×3 Medium | `test_account_locks_after_five_failures`, `test_login_is_rate_limited`, `test_common_password_is_refused_but_a_passphrase_is_welcome` |
| T2 | Spoofing | Learning which usernames exist from messages or timing (MC2) | TB1 | 3×1 Medium | One message for every failure; dummy hash for unknown and deactivated accounts | SR5 | 1×1 Low | `test_wrong_password_and_unknown_user_get_the_same_message`, `test_manager_deactivates_and_reactivates_a_student` |
| T3 | Spoofing | Phished or stolen manager password; guessing the 6-digit code (MC3, MC12) | TB1 | 2×3 High | Two-factor login required for the manager; code attempts limited to 10/min; failed codes audited | SR20, SR19 | 1×3 Medium | `test_service_manager_must_set_up_two_step_login`, `test_adviser_with_mfa_needs_a_code` |
| T4 | Spoofing | Session cookie stolen or fixed | TB1 | 2×3 High | HTTPS only, HSTS, HttpOnly, SameSite, new session at login, 20-minute idle timeout | SR6, SR16 | 1×2 Low | `test_session_cookie_is_https_only`, `test_login_session_expires_after_20_idle_minutes`, `test_plain_http_is_redirected_to_https` |
| T5 | Spoofing | The manager sets weak adviser passwords or knows them | TB1 | 2×2 Medium | Random temporary password shown once, forced change, 24-hour expiry | SR23 | 1×2 Low | `test_new_adviser_must_replace_the_temporary_password`, `test_unused_temporary_password_expires_after_24_hours`, `test_temporary_password_is_shown_once_and_never_in_the_cookie` |
| T6 | Tampering | SQL injection through a form field (MC6) | TB2 | 3×3 High | Parameterised queries only | SR1 | 1×3 Medium | `test_parameterised_query_blocks_sql_injection` |
| T7 | Tampering | A forged request from another website (MC7) | TB1 | 2×2 Medium | CSRF token on every POST; SameSite cookie | SR4 | 1×2 Low | `test_post_without_csrf_token_is_rejected` |
| T8 | Tampering | Editing or withdrawing another student's request | TB1 | 3×3 High | Ownership check on every route | SR8 | 1×3 Medium | `test_student_cannot_edit_or_archive_another_students_case` |
| T9 | Tampering | NoSQL operator injection into MongoDB (MC11) | TB2 | 2×2 Medium | `clean_text` refuses non-text and `$`; ObjectId checked | SR24 | 1×2 Low | `test_mongo_refuses_operator_injection` |
| T10 | Tampering | Changing encrypted text in the database file | TB2 | 1×3 Medium | Fernet's HMAC detects any change | SR12 | 1×1 Low | `test_description_is_encrypted_in_the_database` |
| T11 | Repudiation | A user denies an action, or an insider edits the log (MC8) | TB2 | 2×3 High | Append-only triggers, hash chain, off-site HMAC copy, integrity checks on the dashboard | SR10 | 1×3 Medium | `test_audit_log_cannot_be_edited_or_deleted`, `test_tampering_is_detected`, `test_rebuilt_audit_chain_is_caught_by_the_offsite_copy` |
| T12 | Information disclosure | A student reads another student's request (MC4, IDOR) | TB1 | 3×3 High | Ownership check (403) | SR8 | 1×3 Medium | `test_student_cannot_open_another_students_case`, `test_student_dashboard_shows_only_their_own_requests` |
| T13 | Information disclosure | An adviser reads requests outside their specialism (MC5) | TB1 | 3×3 High | Need-to-know by specialism and assignment | SR8 | 1×3 Medium | `test_adviser_sees_only_their_specialism`, `test_other_adviser_cannot_change_an_assigned_case`, `test_adviser_dashboard_shows_queue_and_own_cases` |
| T14 | Information disclosure | A student sees internal staff notes | TB1 | 2×2 Medium | Internal notes filtered on the server | SR9 | 1×2 Low | `test_adviser_assigns_replies_and_adds_internal_note` |
| T15 | Information disclosure | Stolen database file or backup (MC9) | TB2, TB3 | 2×3 High | Encryption at rest; key outside the database and Git; one file per role | SR12, SR13, SR15 | 1×3 Medium | `test_description_is_encrypted_in_the_database`, `test_notes_are_encrypted_in_the_database`, `test_mfa_secret_is_encrypted` |
| T16 | Information disclosure | A stack trace, debug page or storage name reveals internals | TB1 | 2×2 Medium | Debug off, generic error pages, no database names on screen | SR11 | 1×1 Low | `test_unknown_page_shows_friendly_error`, `test_accounts_pages_do_not_name_the_databases` |
| T17 | Information disclosure | XSS injected through a request title (MC6) | TB1 | 3×3 High | Jinja auto-escaping; strict CSP with no inline script; JavaScript only from `static/` files | SR11 | 1×2 Low | `test_security_headers_are_sent`, `test_password_boxes_get_a_show_button_without_weakening_the_csp` |
| T18 | Information disclosure | Re-identifying a student from a small count (MC10) | TB1 | 2×2 Medium | Counts under 3 shown as "<3" | SR18 | 1×1 Low | `test_statistics_hide_small_numbers` |
| T19 | Information disclosure | Personal data exposed in the cloud | TB2 | 2×3 High | No personal data in MongoDB; audit copy pseudonymised with HMAC | SR24 | 1×2 Low | `test_seed_resources_stores_only_public_data`, `test_login_writes_a_security_event_to_mongodb` |
| T20 | Information disclosure | Secrets or databases committed to GitHub | TB0, TB3 | 2×3 High | Environment variables, `instance/` and `*.db` in `.gitignore` | SR13 | 1×3 Medium | Manual: `git ls-files` shows no `.db`, `.key` or `instance/` |
| T21 | Denial of service | Flooding or very large requests | TB1 | 3×2 High | Rate limits, 1 MB limit, field-length limits | SR19, SR11 | 2×2 Medium | `test_huge_request_is_refused`, `test_request_size_is_limited` |
| T22 | Denial of service | MongoDB Atlas unavailable | TB2 | 2×2 Medium | The app keeps working: the SQLite audit row is still written, the Help page explains | NFR3 | 2×1 Low | `test_app_keeps_working_when_mongodb_is_down` |
| T23 | Elevation of privilege | A student opens adviser or manager pages | TB1 | 3×3 High | Deny by default on every route | SR7 | 1×3 Medium | `test_student_cannot_open_admin_pages`, `test_advisers_cannot_use_student_pages`, `test_pages_need_login` |
| T24 | Elevation of privilege | A deactivated adviser or student keeps using an open session | TB1 | 2×3 High | Flask-Login re-checks `is_active` on every request | SR22, SR7 | 1×1 Low | `test_deactivated_adviser_is_logged_out_immediately`, `test_deactivated_student_is_logged_out_immediately` |
| T25 | Elevation of privilege | A vulnerable package or insecure code pattern | TB0 | 2×3 High | pip-audit and Bandit in CI, pinned versions, PR review route | SR14, SR21 | 1×3 Medium | GitHub Actions runs on every push |

## 3.5 Threats found during testing (added after the first model)

Threat modelling was repeated as the app grew. These rows came from my own demonstrations and questions, not from
the first STRIDE pass:

| ID | STRIDE | Found when | Threat | Response | Residual |
|---|---|---|---|---|---|
| T26 | Tampering / Repudiation | Milestone 6: I asked what happens if two advisers take the same request at once | Both advisers were told they had the case and both were audited, although only one really had it | Assign uses `AND adviser_id IS NULL` and reads the row back; only the winner is told and audited (SR10) | Low; `test_only_the_first_of_two_advisers_gets_the_case` |
| T27 | Repudiation | Milestone 8 demo: I logged in as a student while still logged in as the manager | The manager's session ended silently, with no logout row in the audit log | `end_current_session` ends the old session and records it on both login paths (SR6, SR10) | Low; `test_after_logout_protected_pages_send_you_to_login` |
| T28 | Spoofing | Documentation review: the two-factor code page had no route-specific limit | Someone with the password could try many 6-digit codes, limited only by the global 300/min | Code attempts limited to 10/min (SR19) | Medium (accepted, see `05-evaluation.md`); `test_adviser_with_mfa_needs_a_code` |
| T29 | Information disclosure | Documentation review | A request number that does not exist returns 404, while someone else's returns 403, so a student can learn roughly how many requests exist | Accepted: no content or owner is revealed; future work in `05-evaluation.md` | Low |
| T30 | Information disclosure | Milestone 8: reviewing the two-factor setup page | The setup page showed the secret three times (QR code, key and an `otpauth://` link) | The raw link was removed; the QR code is drawn on the server, never by an outside service | Low; `test_service_manager_must_set_up_two_step_login` |
