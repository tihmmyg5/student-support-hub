# 4. Traceability: scenario → business need → threat → requirement → code → test → commit

> **Authorship:** drafted with the help of Claude (Anthropic) from my requirements, code, tests and Git history,
> then checked against the repository at `v1.0.0` and edited by me. See `ai-statement.md`.

Keys: BO/FR/BR = `01-business-and-functional-requirements.md`; MC and SR = `02-security-requirements.md`; T = `03-threat-model.md`.
Commit hashes are short hashes on `develop`; `git show <hash>` displays each one.

## 4.1 One requirement traced end to end (example: SR8, need-to-know)

| Step | Artefact |
|---|---|
| Scenario | Requests contain health, disability and money problems; today they sit in shared inboxes |
| Business need | BO3: sensitive information is seen only by people who need it |
| Misuse case | MC4: a student changes `/cases/7` to `/cases/8`; MC5: an adviser opens a request outside their specialism |
| Threats | T8, T12, T13 (IDOR, over-sharing), rated High before controls |
| Requirement | SR8: students see only their own requests; advisers see only their specialism's queue and the requests they took |
| Design | Deny-by-default role classes (`models.py`): the base class refuses every case; `Student` and `Adviser` switch on only what they need |
| Code | `cases.py` own_case_or_403 (typed by me), `adviser.py` adviser_case_or_403 (typed by me), `models.py` can_view_case / can_change_case, `dashboards.py` (queries filtered by user) |
| Tests | `test_student_cannot_open_another_students_case`, `test_student_cannot_edit_or_archive_another_students_case`, `test_adviser_sees_only_their_specialism`, `test_other_adviser_cannot_change_an_assigned_case`, `test_student_dashboard_shows_only_their_own_requests`, unit tests in `RoleClassTests` |
| Commits | c48848a (schema owner column), 069b081 (ownership checks), 29414da (adviser need-to-know), 9d4bd98 (tests), 02943b3 (dashboards), 8eef581 (dashboard tests) |
| Residual risk | Medium → accepted (an insider adviser can still read their own specialism's queue; see `05-evaluation.md`) |

## 4.2 Traceability matrix

| SR | Business need | Threats | Code | Tests | Milestone (tag) | Commits |
|---|---|---|---|---|---|---|
| SR1 | BO3 | T6 | `db.py` | `test_parameterised_query_blocks_sql_injection` | M2 (v0.2.0) | 4332f59, 195269d, 29414da |
| SR2 | BO3, FR4 | T6, T9, T17 | `cases.py` case_problems; `auth.py` account_problems; `adviser.py` status; `mfa.py` code_is_valid; `schema.sql` CHECK | `test_case_rejects_unknown_category_and_short_text`, `test_closing_a_case_records_closed_at_and_rejects_bad_status`, `test_register_rejects_weak_password_and_bad_email` | M2, M5, M8 | c48848a, 069b081, 1eae171 |
| SR3 | FR1, FR2 | T1, T15 | `auth.py` password_problems, hash_password; `common_passwords.txt`; `static/show-password.js` | `test_register_creates_student_with_argon2_hash`, `test_common_password_is_refused_but_a_passphrase_is_welcome`, `test_password_boxes_get_a_show_button_without_weakening_the_csp`, `PasswordPolicyTests` (7 unit tests) | M4 (v0.4.0) | c48848a, 50d4421, d7edd04, 83d776a, 3477646 |
| SR4 | FR4–FR24 | T7 | `extensions.py`, `security.py` | `test_post_without_csrf_token_is_rejected` | M3 (v0.3.0) | a778bf0, 50d4421 |
| SR5 | FR2 | T1, T2 | `auth.py` login, record_failed_login, is_locked | `test_account_locks_after_five_failures`, `test_wrong_password_and_unknown_user_get_the_same_message`, `test_manager_deactivates_and_reactivates_a_student` | M4, M8 | c48848a, 83d776a, 9173c37, 02943b3 |
| SR6 | FR2 | T4, T27 | `app.py` config; `auth.py` end_current_session, start_session | `test_session_cookie_is_https_only`, `test_login_session_expires_after_20_idle_minutes`, `test_after_logout_protected_pages_send_you_to_login` | M1, M4, M8 | 1957179, 2d0290c, 83d776a, 2fe30ea, f80a96d |
| SR7 | BO3 | T23, T24 | `security.py` role_required; `models.py` | `test_pages_need_login`, `test_student_cannot_open_admin_pages`, `test_advisers_cannot_use_student_pages`, `test_only_the_manager_can_deactivate_a_student`, `test_admin_is_denied_by_default` | M4, M6, M7, M8 | 1ff8a93, 29414da, 7bb222d, 02943b3 |
| SR8 | BO3, FR5, FR11 | T8, T12, T13 | see 4.1 | see 4.1 | M5, M6, M8 | c48848a, 069b081, 29414da, 9d4bd98, 02943b3, 8eef581 |
| SR9 | FR12 | T14 | `cases.py` list_notes | `test_adviser_assigns_replies_and_adds_internal_note` | M6 (v0.6.0) | c48848a, 29414da, 9d4bd98, 02943b3 |
| SR10 | BO4 | T11, T26, T27 | `audit.py`; `schema.sql` triggers; `adviser.py` assign | `test_audit_table_refuses_update_and_delete`, `test_actions_are_written_to_the_audit_log`, `test_tampering_is_detected`, `test_rebuilt_audit_chain_is_caught_by_the_offsite_copy`, `test_only_the_first_of_two_advisers_gets_the_case`, `test_changing_any_value_changes_the_hash` | M2, M4, M6, M7, M8 | c48848a, 2ef2b42, 195269d, 29414da, fb8e121, 2fe30ea, f80a96d |
| SR11 | All | T16, T17, T21, T30 | `security.py`; `errors.py`; `app.py`; `static/*.js` | `test_security_headers_are_sent`, `test_unknown_page_shows_friendly_error`, `test_request_size_is_limited`, `test_accounts_pages_do_not_name_the_databases`, `test_temporary_password_has_a_copy_button_without_weakening_the_csp` | M1, M3, M5, M8 | 1957179, a778bf0, 3cd7789, 3477646, 02943b3, 4a4ab1f, cba894a |
| SR12 | BO3 | T10, T15 | `crypto.py` | `test_description_is_encrypted_in_the_database`, `test_notes_are_encrypted_in_the_database`, `test_mfa_secret_is_encrypted` | M5, M6, M8 | c48848a, 9b0548d, 9d4bd98, 1eae171 |
| SR13 | All | T20 | `app.py`, `crypto.py`, `audit.py`, `.gitignore` | Manual: `git ls-files` shows no `.db`, `.key` or `instance/` | M1, M2 | 1957179, 2732e2e, b4aaee5 |
| SR14 | NFR4 | T25 | `.github/workflows/ci.yml`; `requirements.txt` | Every GitHub Actions run | M1 (v0.1.0) | 21d9d13, a6385cb, 1eae171, 4a4ab1f |
| SR15 | BO3 | T15 | `schema.sql` `-- @db`; `db.py`; `auth.py` find_account | `test_init_db_creates_every_table`, `test_login_checks_only_the_chosen_roles_database` | M2 (v0.2.0) | c48848a, 4332f59 |
| SR16 | FR2 | T4 | `security.py` (Talisman) | `test_plain_http_is_redirected_to_https`, `test_security_headers_are_sent` | M1, M3 | 1957179, a778bf0 |
| SR17 | NFR5 | T20 | `app.py` | `test_development_data_is_kept_apart` | M1, M2 | 1957179, 2732e2e, 2d0290c, b4aaee5 |
| SR18 | BO5, FR20 | T18 | `stats.py` | `test_statistics_hide_small_numbers`, `test_manager_dashboard_is_one_page_overview` | M7, M8 | 7bb222d, fb8e121, 02943b3, 0ce6524 |
| SR19 | FR1, FR2, FR23 | T1, T3, T21, T28 | `extensions.py`, `auth.py`, `mfa.py` | `test_login_is_rate_limited`, `test_adviser_with_mfa_needs_a_code` | M3, M8 | a778bf0, 351ce45 |
| SR20 | FR23 | T3, T30 | `mfa.py` | `test_service_manager_must_set_up_two_step_login`, `test_adviser_with_mfa_needs_a_code`, `test_mfa_secret_is_encrypted` | M8 (v1.0.0) | c48848a, 50d4421, 1eae171, 0aedf92, 4a4ab1f, cba894a |
| SR21 | NFR4 | T25 | GitHub process | Pull request history (`06-development-process.md`) | All | 21d9d13 and every merge commit |
| SR22 | BO4, FR8, FR18, FR24 | T24 | `cases.py` archive; `admin.py` toggle_adviser, toggle_student; `models.py` is_active; `app.py` purge-closed | `test_archive_is_a_soft_delete`, `test_purge_removes_only_old_closed_cases`, `test_deactivated_adviser_is_logged_out_immediately`, `test_deactivated_student_is_logged_out_immediately`, `test_older_database_gets_the_active_column` | M5, M7, M8 | c48848a, 069b081, 725f6aa, 7bb222d, 02943b3, 8eef581 |
| SR23 | FR16 | T5 | `auth.py` generate_temporary_password, temporary_password_expired, require_own_password; `admin.py` | `test_new_adviser_must_replace_the_temporary_password`, `test_unused_temporary_password_expires_after_24_hours`, `test_temporary_password_is_shown_once_and_never_in_the_cookie`, `test_generated_temporary_password_meets_the_policy` | M7 (v0.7.0) | c48848a, 9173c37, 7bb222d, fb8e121 |
| SR24 | BO3, BO6 | T9, T19 | `mongo.py`; `resources.py`; `audit.py` mirror_event | `test_seed_resources_stores_only_public_data`, `test_mongo_refuses_operator_injection`, `test_login_writes_a_security_event_to_mongodb`, `test_only_the_manager_can_change_resources` | M2, M4, M7 | 85ceb99, 34f3272, a6385cb, 195269d, 2ef2b42, 7bb222d |

## 4.3 Business objectives covered

| Business objective | Security requirements | Functional requirements |
|---|---|---|
| BO1 Raise and follow a request | SR2, SR4, SR6, SR12 | FR1–FR8 |
| BO2 Reach the right adviser | SR8, SR10 (race fix) | FR10–FR13 |
| BO3 Only people who need it | SR1, SR3, SR5, SR7, SR8, SR9, SR12, SR15, SR20, SR24 | FR5, FR11, FR12 |
| BO4 Accountable service | SR10, SR22 | FR21, FR24 |
| BO5 Plan without private details | SR18, SR11 | FR15, FR20 |
| BO6 Self-help | SR24 | FR9, FR22 |

## 4.4 Note on commit messages

From Milestone 1 to 2 and again from Milestone 5 onwards, commit messages name the SRs they implement, so
`git log --grep="SR8"` finds them. Some Milestone 3 and 4 commits name the control instead of the SR number (for
example "role classes with deny-by-default"); for those, this table links the SR to the commit that added the code.
