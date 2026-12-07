# Test plan and results: Student Support Hub

> **Authorship:** drafted with the help of Claude (Anthropic) from my test files and demonstrations, then checked
> against the tests at `v1.0.0` and edited by me. See `ai-statement.md`.

Organised by the testing types in the COM7033 Week 9 lecture (*Testing in Secure Software Development*).
Automated tests run with `python -m pytest -v` on every push and pull request (GitHub Actions), together with
Bandit and pip-audit.

**Result at v1.0.0: 100 automated tests, 100 passed.** pytest is used for integration, system and end-to-end
tests; Python's built-in `unittest` for the unit tests in `tests/test_units.py`. MongoDB is replaced by
**mongomock**, so the tests never touch Atlas and CI never needs its password. Each test gets fresh, throwaway
SQLite files and a reset rate-limit count (`tests/conftest.py`).

## 0. Test files

| File | Tests | Covers |
|---|---|---|
| `test_m1_skeleton.py` | 3 | Home page, development data kept apart, HTTPS-only session cookie |
| `test_m2_database.py` | 7 | Schema, `init-db`, SQL injection, foreign keys, append-only audit, MongoDB public data and NoSQL injection |
| `test_m3_security.py` | 4 | Security headers, HTTP → HTTPS redirect, 1 MB limit, friendly errors |
| `test_m4_auth.py` | 18 | Registration, login, lockout, enumeration, CSRF, roles, rate limits, session timeout, audit copy to MongoDB |
| `test_m5_cases.py` | 8 | Request create/read/update/withdraw, encryption, ownership, validation, confirmation |
| `test_m6_adviser.py` | 10 | Queue by specialism, assignment race, replies and internal notes, status, encryption of notes |
| `test_m7_admin.py` | 18 | Adviser accounts, temporary passwords, audit log and tampering, statistics, resources, retention, MongoDB down |
| `test_m8_release.py` | 6 | Two-factor login, end-to-end journey, form labels, logout and account switching |
| `test_student_accounts.py` | 9 | Dashboards for every role, student deactivation, database upgrade, Copy button, no database names |
| `test_show_password.py` | 1 | Show/Hide password without weakening the CSP |
| `test_units.py` | 16 | Password policy, role classes, audit hash (unit tests, `unittest`) |
| **Total** | **100** | |

## 1. Functional testing (does each feature behave correctly?)

| Feature | Valid input | Invalid input / misuse | Tests |
|---|---|---|---|
| Registration | Student saved with an Argon2id hash | Weak password, bad email, duplicate username refused | `test_register_creates_student_with_argon2_hash`, `test_register_rejects_weak_password_and_bad_email`, `test_register_rejects_duplicate_username` |
| Login and logout | Correct details log in; logout ends the session | Wrong password and unknown user get the same message | `test_login_and_logout`, `test_wrong_password_and_unknown_user_get_the_same_message` |
| Password change | Works with the current password | Refused without it | `test_password_change_needs_the_current_password` |
| Requests (CRUD) | A student creates, reads, edits and withdraws their own requests | Another student's request gives 403; editing after an adviser takes it is refused | `tests/test_m5_cases.py`, `test_student_cannot_edit_after_an_adviser_takes_the_case` |
| Adviser casework | Take a case, reply, internal note, change status and priority | Bad status refused; another adviser cannot change it | `tests/test_m6_adviser.py` |
| Manager | Create and edit advisers, deactivate and reactivate advisers and students, statistics, audit log, resources | Students and advisers get 403 | `tests/test_m7_admin.py`, `tests/test_student_accounts.py` |
| Dashboards | Each role sees only its own data on one page | Another student's or specialism's request never appears | `test_student_dashboard_shows_only_their_own_requests`, `test_adviser_dashboard_shows_queue_and_own_cases`, `test_manager_dashboard_is_one_page_overview` |
| Two-factor login | Manager sets it up with a QR code or key; correct code logs in | Wrong code refused; password alone not enough | `test_service_manager_must_set_up_two_step_login`, `test_adviser_with_mfa_needs_a_code` |
| Help resources | Public page lists MongoDB resources by category | Non-https link refused; only the manager can edit | `test_resources_page_is_public_and_filters_by_category`, `test_only_the_manager_can_change_resources` |

## 2. Unit testing (single functions or classes, no web request)

`tests/test_units.py` uses `unittest.TestCase` and runs on its own with `python -m unittest tests.test_units -v`:

| Class | Tests | What is checked |
|---|---|---|
| `PasswordPolicyTests` | 7 | Length, blocklist and its variants, passphrases accepted, service name and username refused, generated temporary passwords meet the policy |
| `RoleClassTests` | 8 | Deny by default, own cases only, specialism queue, only the assigned adviser can change a case, edit window, deactivation, session id names the role |
| `HashChainTests` | 1 | Changing any value changes the audit hash |

## 3. Integration testing (components working together)

| Component A | Component B | What is checked | Test |
|---|---|---|---|
| Flask routes | SQLite | Registration inserts a hashed user in `students.db` only | `test_register_creates_student_with_argon2_hash`, `test_login_checks_only_the_chosen_roles_database` |
| Flask routes | MongoDB | Login writes a security event with a time and a keyed hash, no action, user or target | `test_login_writes_a_security_event_to_mongodb` |
| CLI | SQLite + MongoDB | `init-db` builds 4 files and upgrades older ones; `seed-resources` stores only public data | `test_init_db_command_runs`, `test_older_database_gets_the_active_column`, `test_seed_resources_stores_only_public_data` |
| Login route | Session | New session, 20-minute idle timeout | `test_login_session_expires_after_20_idle_minutes` |
| Forms | Fernet | Request text, notes and two-factor secrets stored as ciphertext | `test_description_is_encrypted_in_the_database`, `test_notes_are_encrypted_in_the_database`, `test_mfa_secret_is_encrypted` |
| Assign route | SQLite (concurrent update) | Two advisers take the same case: only the first wins, only that is audited | `test_only_the_first_of_two_advisers_gets_the_case` |
| Audit | SQLite + MongoDB | A chain rebuilt with file access is caught by the off-site copy | `test_rebuilt_audit_chain_is_caught_by_the_offsite_copy` |

## 4. System and end-to-end testing (the whole application)

| Scenario | Expected result | Test |
|---|---|---|
| Student → adviser → manager journey across every role and boundary | Each role sees only what it should, at every step | `test_end_to_end_support_journey` |
| Logout, then revisit protected pages; log in as someone else without logging out | Redirect to login; the first session ends and is audited; its pages are refused | `test_after_logout_protected_pages_send_you_to_login` |
| Manager without two-factor login | Sent to setup before any page | `test_service_manager_must_set_up_two_step_login` |
| A deactivated student or adviser with an open session | Logged out on the next click | `test_deactivated_student_is_logged_out_immediately`, `test_deactivated_adviser_is_logged_out_immediately` |
| Unknown page | Friendly 404, no stack trace | `test_unknown_page_shows_friendly_error` |

## 5. Security testing

| Check | Tool / test |
|---|---|
| SQL injection | `test_parameterised_query_blocks_sql_injection` |
| NoSQL injection (`{"$ne": ""}`, `$where`) | `test_mongo_refuses_operator_injection` |
| CSRF, including the HTTPS Referer check | `test_post_without_csrf_token_is_rejected` |
| Broken access control / IDOR | `test_student_cannot_open_another_students_case`, `test_student_cannot_edit_or_archive_another_students_case`, `test_student_cannot_open_admin_pages`, `test_advisers_cannot_use_student_pages`, `test_adviser_sees_only_their_specialism`, `test_only_the_manager_can_deactivate_a_student` |
| Authentication robustness | `test_account_locks_after_five_failures`, `test_login_is_rate_limited`, `test_common_password_is_refused_but_a_passphrase_is_welcome`, two-factor code limit in `test_adviser_with_mfa_needs_a_code` |
| Tampering and repudiation | `test_audit_log_cannot_be_edited_or_deleted`, `test_tampering_is_detected`, `test_rebuilt_audit_chain_is_caught_by_the_offsite_copy` |
| Headers, HTTPS, CSP kept strict | `test_security_headers_are_sent`, `test_plain_http_is_redirected_to_https`, the three "without weakening the CSP" tests |
| Information disclosure | `test_admin_never_sees_password_hashes`, `test_admin_overview_shows_no_case_text`, `test_accounts_pages_do_not_name_the_databases`, `test_temporary_password_is_shown_once_and_never_in_the_cookie` |
| Static analysis (SAST) | **Bandit** on every push: no issues |
| Vulnerable packages (SCA) | **pip-audit** on every push: no known vulnerabilities |
| Dynamic scan (DAST) | **OWASP ZAP**: see section 8 |

## 6. Other non-functional testing

| Type | What | Test / method |
|---|---|---|
| Performance / stress | A request over 1 MB is refused gracefully (413) | `test_huge_request_is_refused`, `test_request_size_is_limited` |
| Reliability | MongoDB down: login still works, the event is kept in SQLite, the Help page explains | `test_app_keeps_working_when_mongodb_is_down` (uses `unittest.mock`) |
| Usability / accessibility | Every form field has a label (WCAG 1.3.1); Show/Hide password; a confirmation question before withdraw, remove and deactivate; Copy buttons; all from CSP-allowed files, never inline script | `test_every_form_field_has_a_label`, `test_password_boxes_get_a_show_button_without_weakening_the_csp`, `test_withdraw_asks_for_confirmation_without_weakening_the_csp`, `test_manager_is_asked_to_confirm_remove_and_deactivate`, `test_temporary_password_has_a_copy_button_without_weakening_the_csp` |
| Compliance (UK GDPR) | No personal data in MongoDB; small counts hidden; retention purge | `test_seed_resources_stores_only_public_data`, `test_statistics_hide_small_numbers`, `test_purge_removes_only_old_closed_cases` |
| Maintainability | Modular blueprints, one test file per milestone, CI on every change | GitHub Actions history |

## 7. User acceptance testing (manual, in Safari over HTTPS)

| Role | Scenario | Pass when | Date / tester / result |
|---|---|---|---|
| Student | Register, log in, submit a Wellbeing request, follow it on the dashboard, read the adviser's reply, withdraw a request | Each step is clear; errors explain what to fix; withdrawn requests listed separately | 2026-12-06 / Gabriel / Pass |
| Adviser | First login with a temporary password; take the request; reply; add an internal note; set In progress and High | Forced password change; queue shows only the specialism; note hidden from the student | 2026-12-06 / Gabriel / Pass |
| Service manager | Set up two-factor login by QR code; create an adviser and copy the temporary password; deactivate and reactivate a student; check the dashboard and audit log | Both audit checks show OK; a deactivated student gets the generic message; every action appears in the log | 2026-12-06 / Gabriel / Pass |
| Account switching | Log in as a student while logged in as the manager | The manager's logout appears in the audit log before the student's login | 2026-12-06 / Gabriel / Pass (after the fix) |
| Anyone | Use the Help page and login form with the keyboard only | Every control reachable and labelled | Not yet tested (future work) |


## 8. Dynamic scan: OWASP ZAP

**Method:** OWASP ZAP 2.17.1 automated scan (traditional spider + active scan, "Dev Standard" policy) against
`https://127.0.0.1:5001`, development data only, on 7 December 2026. Report: `docs/zap/zap-report.html`.

| Risk level | Alerts | What I did |
|---|---|---|
| High | 0 | — |
| Medium | 1: Sub Resource Integrity attribute missing | **Accepted.** The Google Fonts stylesheet has no `integrity` hash because Google generates that CSS dynamically, so SRI cannot be used with it; the CSP allows only the two Google font hosts. Fix: host the fonts on the server (R16) |
| Low | 1: Server leaks version information via the "Server" header | **Development only.** Flask's development server (Werkzeug) names its version; in production Nginx sits in front with `server_tokens off` (R5, `08-deployment-guide.md`) |
| Informational | 5: authentication request identified; suspicious comments; re-examine Cache-Control; session management response identified; user-controllable HTML attribute (potential XSS) | **No action needed.** The login form and session cookie are expected (cookie is Secure, HttpOnly, SameSite, SR6); the "suspicious" comments are explanatory comments in the JavaScript files with no secrets; pages already send `Cache-Control: no-store` (SR11); the reflected value is auto-escaped by Jinja and the CSP blocks inline script (SR11), so it is a false positive |

ZAP reported no missing security headers, no CSRF weakness and no injection, which confirms SR4, SR11 and SR16
from outside the application. Limit: the scan was not authenticated, so pages behind login were tested by the
automated tests (sections 1–5), not by ZAP.

## 9. STRIDE-based threat testing

The scenario asks for STRIDE-based threat testing. Every threat in `03-threat-model.md` has a **Test evidence**
column naming the automated test that tries the attack; this summary counts them by category.

| STRIDE category | Threats | Example test (an attack that must fail) |
|---|---|---|
| Spoofing | T1–T5, T28 | `test_account_locks_after_five_failures`, `test_adviser_with_mfa_needs_a_code` |
| Tampering | T6–T10, T26 | `test_parameterised_query_blocks_sql_injection`, `test_student_cannot_edit_or_archive_another_students_case` |
| Repudiation | T11, T27 | `test_rebuilt_audit_chain_is_caught_by_the_offsite_copy`, `test_after_logout_protected_pages_send_you_to_login` |
| Information disclosure | T12–T20, T29, T30 | `test_student_cannot_open_another_students_case`, `test_statistics_hide_small_numbers` |
| Denial of service | T21, T22 | `test_huge_request_is_refused`, `test_app_keeps_working_when_mongodb_is_down` |
| Elevation of privilege | T23–T25 | `test_student_cannot_open_admin_pages`, `test_deactivated_adviser_is_logged_out_immediately` |

CRUD operations and authentication, the other two areas the scenario names, are covered in sections 1 and 5.
