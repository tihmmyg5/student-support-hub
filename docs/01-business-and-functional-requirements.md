# 1. Business and functional requirements

> **Authorship:** drafted with the help of Claude (Anthropic) from my design decisions, my code and my AI use
> log, then checked against the code at `v1.0.0` and edited by me. See `ai-statement.md`.

**Contents:** 1.1 Scenario · 1.2 Business goal · 1.3 Business objectives · 1.4 Stakeholders · 1.5 Request
lifecycle · 1.6 Functional requirements by role · 1.7 Business rules · 1.8 CRUD matrix · 1.9 Non-functional
requirements · 1.10 How the system supports the business goal

## 1.1 Scenario and problem

A university runs a Student Support Service that handles requests about wellbeing, academic support, financial
concerns, disability support and accommodation. The service currently relies on **email and spreadsheets**. The
scenario names three problems with this previous way of operation:

1. **Security concerns (previous system):** emails and spreadsheets can be forwarded, copied or opened by anyone
   with access to the inbox or file. *How my app addresses it:* role-based, need-to-know access, strong
   authentication (Argon2id passwords, lockout, two-factor login for the manager), encryption at rest and
   HTTPS (BO3); the full set of controls is SR1–SR24 in `02-security-requirements.md`.
2. **Poor auditing (previous system):** email and spreadsheets do not reliably record who viewed or changed a
   case. *How my app addresses it:* a tamper-evident audit log of every key action, with an off-site copy (BO4).
3. **Inconsistent case management (previous system):** without a shared workflow, requests can be missed or
   handled differently by different staff, and students cannot see progress. *How my app addresses it:* one
   request lifecycle, a queue per specialism, and a status the student can follow (BO1, BO2, BO5).

I was commissioned to design and develop a secure web application that lets students submit support requests and
lets staff manage those cases securely.

These requests often contain **special category data** under UK GDPR Art. 9 (data concerning health, which
includes disability). The system must therefore apply data protection by design and by default (UK GDPR Art. 25)
and appropriate technical and organisational security measures (UK GDPR Art. 32). Financial details are not
special category data, but they are still confidential personal data and are protected in the same way (see
`02-security-requirements.md` 2.1).

## 1.2 Business goal

Give students **one secure place** to ask for help and follow their request; give advisers an **organised queue**
of the requests they are responsible for; and give the service manager **oversight of the service without access
to the private content of requests**, while keeping every sensitive detail confidential, accurate and accountable.

## 1.3 Business objectives

| ID | Objective | Measure of success | Met by (evidence) |
|---|---|---|---|
| BO1 | Students have one secure application to ask for help, instead of email and spreadsheets | A request is created in one form; the student's dashboard shows where each request is, with its replies and history | FR3–FR8; `test_student_submits_and_sees_own_case`, `test_end_to_end_support_journey` |
| BO2 | Requests reach the right adviser quickly | A request appears only in the queue of advisers with that specialism; the first adviser to take it owns it | FR11; `test_adviser_sees_only_their_specialism`, `test_only_the_first_of_two_advisers_gets_the_case` |
| BO3 | A student's health or academic problem is seen only by the people who need to see it, and personal information never leaves the server | Role, ownership and need-to-know checks on every request; encryption at rest; personal data stays in SQLite, while MongoDB holds only public help links and a coded copy of the audit log | SR7, SR8, SR9, SR12, SR24; the access-control tests listed in `04-traceability.md` | `04-traceability.md` |
| BO4 | The service is accountable | Every important action is recorded in a tamper-evident log the manager can verify | SR10; `test_tampering_is_detected`, `test_rebuilt_audit_chain_is_caught_by_the_offsite_copy` |
| BO5 | The manager can plan the service without reading private details | Counts by category and status, small numbers hidden; dashboard shows metadata only | FR15, FR20, SR18; `test_admin_overview_shows_no_case_text`, `test_statistics_hide_small_numbers` |
| BO6 | Students can help themselves | A public Help page with trusted links the manager keeps up to date | FR9, FR22; `test_resources_page_is_public_and_filters_by_category` |

## 1.4 Stakeholders and their needs

| Stakeholder | Needs | Concerns | How my design answers them |
|---|---|---|---|
| **Student** | Register, ask for help, see progress, talk to the adviser, correct or withdraw a request | Privacy of health and personal details; plain language; works on a shared library PC | Own data only, encryption, 20-minute idle timeout, Show/Hide password, a confirmation question before withdrawing |
| **Adviser** (staff) | A clear queue for their specialism, take a case, reply, private notes, set status and priority | Seeing only what they need; not being blamed for another adviser's action | Need-to-know by specialism and assignment, internal notes, audit log names who did what |
| **Service manager** (administrator) | Manage adviser and student accounts, see the state of the service on one page, statistics, audit log, help resources | Staff accounts kept secure; accountability; must not need to read case text | Metadata-only dashboard, temporary passwords, required two-factor login, audit integrity checks |
| **University / Data Protection Officer** | UK GDPR and Data Protection Act 2018 compliance | Data minimisation, storage limitation, security of processing (Art. 5, 25, 32) | Data classification, no personal data in the cloud database, soft delete + retention purge, encryption |
| **IT operations** | Run, back up and patch the service | Secrets, dependencies, separate test and live data | Secrets from the environment, development/production split, pinned packages scanned in CI on every push, so problems are caught early (shift-left security) |

## 1.5 Request lifecycle

```mermaid
stateDiagram-v2
    [*] --> Open: student submits (priority = Normal)
    Open --> InProgress: an adviser of that specialism takes it
   InProgress --> Closed: assigned adviser resolves and closes it
    Open --> Withdrawn: student withdraws (after a confirmation)
    InProgress --> Withdrawn: student withdraws
    Closed --> Purged: retention period ends (purge-closed, default 365 days)
    Withdrawn --> Purged: retention period ends
    InProgress: In progress
    Withdrawn: Withdrawn (archived = 1, status Closed)
    note left of Open
        The student can edit the request
        until an adviser takes it
    end note
    note left of InProgress
        Replies, internal notes and
        priority set by the adviser
    end note
```

## 1.6 Functional requirements by role

### Student

| ID | Requirement | Where |
|---|---|---|
| FR1 | Register an account (username, full name, email, password) | `auth.py` register |
| FR2 | Log in, log out and change password | `auth.py` login, logout, change_password |
| FR3 | See a personal dashboard: requests by stage, the five most recently updated, three help links | `app.py` dashboard, `dashboards.py` student_summary |
| FR4 | Create a support request: category from a fixed list, title (5–120 characters), description (20–2000 characters) | `cases.py` new, case_problems |
| FR5 | List own requests (active, or withdrawn on a separate list) and open each one with its status and the adviser's replies, never internal notes | `cases.py` list_cases, view, list_notes |
| FR6 | Edit own request until an adviser takes it | `cases.py` edit, `models.py` Student.can_change_case |
| FR7 | Reply to the adviser on own request, while it is not closed | `cases.py` reply |
| FR8 | Withdraw own request (soft delete) after a confirmation question: "Withdraw this request? You will not be able to edit it or send messages afterwards." | `cases.py` archive, `static/confirm.js` |
| FR9 | Read the public home page and the Help page, filtered by category (no account needed) | `app.py` home, `resources.py` public_list |
### Adviser

| ID | Requirement | Where |
|---|---|---|
| FR10 | See a workload dashboard: waiting in my queue, my open cases (most urgent first), high/urgent, closed | `dashboards.py` adviser_summary |
| FR11 | See the queue of unassigned requests in my specialism and take any of them, one at a time (no limit on how many I hold) | `adviser.py` queue, assign |
| FR12 | Reply to the student and add internal notes the student never sees | `adviser.py` note |
| FR13 | Change status (Open, In progress, Closed) and priority (Low, Normal, High, Urgent) of my cases | `adviser.py` status |
| FR14 | Replace the temporary password at first login; optionally turn on two-factor login | `auth.py` change_password, `mfa.py` setup |

### Service manager (administrator)

| ID | Requirement | Where |
|---|---|---|
| FR15 | See the whole service on one dashboard: cases, people, security checks (audit chain, off-site copy, failed logins in 24 hours), cases by category, recent activity | `admin.py` home |
| FR16 | Create adviser accounts with a random temporary password shown once, with a Copy button | `admin.py` users, show_temporary_password |
| FR17 | Edit an adviser's name and specialism; issue a new temporary password | `admin.py` edit_adviser, reset_adviser_password |
| FR18 | Deactivate and reactivate advisers and students (never delete), after a confirmation question | `admin.py` toggle_adviser, toggle_student |
| FR19 | See the list of student and adviser accounts with lock and active status (never password hashes) | `admin.py` users |
| FR20 | View statistics by category and status, with small numbers hidden | `admin.py` statistics, `stats.py` |
| FR21 | View the audit log with its two integrity checks | `admin.py` audit_log, `audit.py` |
| FR22 | Add and remove help resources | `resources.py` manage, delete |
| FR23 | Log in with two-factor authentication (required: QR code or setup key, then a 6-digit code) | `mfa.py` |
| FR24 | Delete closed and withdrawn requests after a retention period (command line) | `app.py` purge-closed |

## 1.7 Business rules

| ID | Rule | Enforced in |
|---|---|---|
| BR1 | A request is visible only to its owner, to advisers of its category while it waits in the queue, and to the adviser who takes it | `models.py` can_view_case |
| BR2 | Advisers take requests themselves from a shared queue (pull model); the manager does not assign them, so no single person decides who sees what | `adviser.py` assign |
| BR3 | If two advisers take the same request at the same moment, only the first succeeds, and only that one is told and audited | `adviser.py` assign (`AND adviser_id IS NULL` + read-back) |
| BR4 | Only the assigned adviser changes status and priority; every request starts at Normal priority | `models.py` Adviser.can_change_case, `schema.sql` default |
| BR5 | Students cannot edit a request once an adviser has taken it (the adviser's work is based on what was written) | `models.py` Student.can_change_case |
| BR6 | Internal notes are never shown to students | `cases.py` list_notes |
| BR7 | The manager sees counts, account states and audit events, never the text of a request | `admin.py`, `stats.py` |
| BR8 | Nothing is hard-deleted by a user: requests are withdrawn and accounts deactivated; only the retention purge deletes | `cases.py` archive, `admin.py` toggles, `app.py` purge-closed |
| BR9 | A temporary password works once, must be replaced at first login and expires after 24 hours unused | `auth.py` temporary_password_expired, require_own_password |
| BR10 | The service manager cannot use any page until two-factor login is set up | `mfa.py` require_manager_mfa |

## 1.8 CRUD matrix (secure create, read, update and delete)

| Data | Create | Read | Update | Delete |
|---|---|---|---|---|
| Support request | Student | Owner; advisers by need-to-know (BR1) | Owner until taken (BR5); assigned adviser: status and priority | Soft delete by owner (withdraw); purge after retention |
| Replies and internal notes | Student (own request), assigned adviser | Student: replies only; adviser: replies and notes | Not editable (they are a record) | Removed only with the request by the retention purge |
| Student account | Student (registers) | Manager (no hashes) | Student (own password) | Deactivate / reactivate by the manager (soft) |
| Adviser account | Manager | Manager (no hashes) | Manager (name, specialism, new temporary password); adviser (own password, two-factor) | Deactivate / reactivate by the manager (soft) |
| Help resource | Manager | Everyone (public) | Remove and add again | Manager |
| Audit event | The system, on every security-relevant action (29 event types: logins and failures, two-factor, every view and change of a request, account changes, statistics and audit views, help resources, retention purges) | Manager | Never (database triggers refuse it) | Never |

Every create, update and delete is a `POST` with a CSRF token (SR4), passes a role check (SR7) and an ownership
or need-to-know check (SR8), is validated on the server (SR2) and is written to the audit log (SR10).

## 1.9 Non-functional requirements

| ID | Category | Requirement | Evidence |
|---|---|---|---|
| NFR1 | Security | Every request passes the security baseline (HTTPS, headers, CSRF, rate limits, size limit) | `02-security-requirements.md`, `tests/test_m3_security.py` |
| NFR2 | Usability and accessibility | Every form field has a label (WCAG 1.3.1); clear error messages; Show/Hide password; confirmation before destructive actions; Copy buttons; a QR code for two-factor setup; readable fonts (Atkinson Hyperlegible) | `test_every_form_field_has_a_label`, UAT in `test-plan.md` |
| NFR3 | Reliability | The app keeps working when MongoDB Atlas is unavailable | `test_app_keeps_working_when_mongodb_is_down` |
| NFR4 | Maintainability | Blueprints per area, commented code, 100 automated tests, CI on every push | `06-development-process.md` |
| NFR5 | Compliance | UK GDPR data minimisation, storage limitation and security of processing; DPA 2018 | `02-security-requirements.md` 2.1, SR22, SR24 |
| NFR6 | Performance | Pages respond without noticeable delay for one service on one server; requests over 1 MB are refused | `test_huge_request_is_refused`; scaling limits in `05-evaluation.md` |

## 1.10 How the system supports the business goal

Students now have one secure application to ask for help instead of email and spreadsheets, and their dashboard
shows where each request is (BO1). Requests go straight to the queue of advisers with the right specialism, and
advisers take them themselves, so nothing waits in a shared inbox (BO2). Role, ownership and need-to-know checks on
every request, together with encryption, mean a student's health or academic problem is seen only by the people
who need to see it, and personal information never leaves the server: it stays in SQLite, while MongoDB in the
cloud holds only public help links and a coded copy of the audit log with no personal details (BO3). Every
important action is written to a hash-chained audit log with an off-site copy, so the service is accountable (BO4).
The service manager plans with counts and account states and never reads the text of a request (BO5), and the
public Help page lets students solve simple problems themselves (BO6).
