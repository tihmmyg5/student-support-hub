# 5. Evaluation: results, residual risks, trade-offs and future work

> **Authorship:** drafted with the help of Claude (Anthropic) from my decisions, demonstrations and AI use log,
> then checked against the code at `v1.0.0` and edited by me. The judgements and decisions are mine; the reflection
> was drafted from my own experiences and reviewed by me. See `ai-statement.md`.

**Contents:** 5.1 What was achieved · 5.2 How well the testing worked · 5.3 Residual risk register · 5.4 Trade-offs
between security, usability and performance · 5.5 Decisions I changed after evaluating them · 5.6 Scalability ·
5.7 Compliance · 5.8 Limitations · 5.9 Future work · 5.10 Reflection

## 5.1 What was achieved

| Measure | Result |
|---|---|
| Business objectives | All six met (`01-business-and-functional-requirements.md` 1.3), each with test evidence |
| Requirements | 24 functional requirements, 10 business rules, 24 security requirements, each traced to code and tests (`04-traceability.md`) |
| Threat model | 30 threats across all six STRIDE categories and four trust boundaries; 25 from the first model, 5 found later through testing (`03-threat-model.md`) |
| Automated tests | 100, all passing: unit, integration, system, end-to-end, security, reliability and accessibility (`test-plan.md`) |
| Static analysis (Bandit) | No issues |
| Dependency scan (pip-audit) | No known vulnerabilities in the pinned packages |
| Dynamic scan (OWASP ZAP 2.17.1) | No High alerts; 1 Medium (Subresource Integrity on Google Fonts, accepted, R16), 1 Low (development server version header, R5), 5 Informational, none needing action (`test-plan.md` 8) |
| Process | 8 milestones, each on a feature branch, merged to `develop` and then `main` through pull requests with passing CI, and tagged `v0.1.0` to `v1.0.0` (`06-development-process.md`) |

## 5.2 How well the testing worked

Testing found real defects, not only confirmed working code. The most useful were:

| What was found | How it was found | Fix |
|---|---|---|
| A Referrer-Policy of `no-referrer` broke every form over HTTPS (Flask-WTF checks the Referer on HTTPS) | Manual testing in a real browser; the HTTP test client could not see it | Referrer-Policy `same-origin`, and a test that posts over HTTPS |
| Two advisers taking the same request were both told they had it, and both were audited | My question in Milestone 6 about a race condition | `AND adviser_id IS NULL` plus a read-back; only the winner is told and audited (T26) |
| My manager dashboard had lost its `@role_required("admin")` (a student got 200 instead of 403) | The existing test `test_student_cannot_open_admin_pages` failed before I committed | Decorator restored: broken access control never reached Git |
| Logging in as another account ended the first session with no audit record, on both login paths | My own demonstration, then reading the audit log | `end_current_session`, with a test that covers both paths (T27) |
| The two-factor code page had no route-specific rate limit | Reviewing the code while writing this documentation | 10 attempts a minute, with a test (T28) |
| CI failed because `pymongo` was missing from `requirements.txt` | GitHub Actions on my pull request | Pinned the package; CI green before merging |

**Limits of the testing.** The Flask test client does not run a browser, so JavaScript (`confirm.js`, `copy.js`,
`show-password.js`) is tested only by checking that the files are served and the CSP allows them; I checked their
behaviour by hand. MongoDB is replaced by mongomock, which does not reproduce Atlas networking or permissions, so
the Atlas set-up (least-privilege user, IP allow-list) was checked manually. There is no load testing, so the
performance claims in 5.6 are reasoned, not measured.

## 5.3 Residual risk register

Ratings use the method in `03-threat-model.md` 3.3 (Likelihood × Impact after controls). **Decision**: *Accept*
(the risk is understood and tolerable for this service), *Reduce* (future work planned) or *Transfer* (to a
provider or the university).

| # | Risk | Why it remains | L × I | Current mitigation | Decision and future work |
|---|---|---|---|---|---|
| R1 | Distributed denial of service | Rate limits count per IP; a botnet spreads requests, and the network fills before Flask sees them | 2×3 High | Per-IP limits, 1 MB limit | **Transfer**: Imperva Cloud WAF with DDoS protection in front of the app (it absorbs floods and adds a second layer against web attacks), or the university's existing network-edge protection |
| R2 | An adviser misuses legitimate access (insider) | Need-to-know limits what they see, but they can read every waiting request in their specialism | 1×3 Medium | Every view and change is audited; manager can deactivate at once | **Reduce**: alert the manager to unusual viewing (for example many cases opened in a short time); periodic access review; after moving to PostgreSQL, Imperva DAM (Database Activity Monitoring) to alert on unusual database access |
| R3 | Adviser accounts without two-factor login | Two-factor is optional for advisers, who read sensitive requests | 2×3 High | Lockout, strong passwords, short sessions, manager's account protected | **Reduce**: make it required for advisers, or university SSO with its MFA; passkeys (phishing-resistant) |
| R4 | Encryption key on the same machine as the data | In development, `secret.key` sits in `instance/development/`; in production the app uses `STUDENTHUB_FERNET_KEY` but, if it is missing, creates a key file instead of refusing to start | 1×3 Medium | File permission 600, gitignored | **Reduce**: production should refuse to start without the key (like the session key); a key management service |
| R5 | Self-signed certificate and Flask development server | `ssl_context="adhoc"` and `app.run()` are for development only | Development only | Labelled as development (SR17) | **Reduce**: Gunicorn behind Nginx with a Let's Encrypt certificate |
| R6 | SR21 not enforced by GitHub | Branch protection is not available for a free private repository, so `main` could be pushed to directly | 1×2 Low | I followed the PR-only route for every milestone; the PR history is the evidence | **Reduce**: GitHub Team or a public repository, where rules can be enforced |
| R7 | Open registration | Any email address can register as a student | 2×1 Low | Students see only their own requests; registration limited to 5/min | **Reduce**: university SSO or email verification |
| R8 | Guessing the two-factor code | Someone with the password can try 10 codes a minute; 3 of 1,000,000 codes are valid at any moment, so a correct guess takes weeks on average; the limit is per IP address, so an attacker with many addresses (a botnet) gets 10 tries a minute from each | 1×3 Medium | 10/min limit; every failed code audited; the password is still needed first | **Reduce**: lock two-factor after a number of failures (per account, not per IP) and alert the manager |
| R9 | Audit copy gap during a MongoDB outage | Rows written while Atlas is down are not copied later | 1×2 Low | The SQLite hash chain still detects changes; a warning is logged | **Reduce**: re-send unmirrored rows when Atlas returns |
| R10 | Whole-chain rebuild with stolen keys | Someone with the server files **and** the audit key could rebuild both copies | 1×3 Medium | Key outside Git; off-site copy | **Reduce**: write-once (WORM) log storage |
| R11 | Two-factor setup secret in the session cookie | During setup the new secret is kept in Flask's signed, but not encrypted, cookie | 1×2 Low | Cookie is HTTPS-only and HttpOnly; removed after setup | **Reduce**: keep the pending secret on the server |
| R12 | Shared library computers | A student may walk away while logged in | 2×2 Medium | 20-minute idle timeout, `no-store` cache, no "remember me" | **Accept**; a shorter timeout for staff |
| R13 | Urgent requests wait in a first-come queue | Priority is set by the adviser after taking a request, so an urgent one waits its turn | 2×2 Medium | Advisers see the queue on their dashboard; the Help page lists support | **Reduce**: a student "This is urgent" option the adviser confirms; crisis contacts on the new-request page |
| R14 | Requests cannot be released or reassigned | No "give back" for advisers; a deactivated adviser's open cases stay with them | 2×2 Medium | Manager can see the counts | **Reduce**: release to queue; manager reassigns using metadata only |
| R15 | Request numbers can be counted | A request that does not exist returns 404, someone else's returns 403 (T29) | 1×1 Low | No content or owner revealed | **Accept**; return 404 for both |
| R16 | Third-party fonts | Pages load fonts from Google Fonts, so Google sees visitors' IP addresses | 1×1 Low | CSP allows only those two Google hosts | **Reduce**: host the fonts on the server |
| R17 | Usernames are case-sensitive | `Acco_Adviser1` and `acco_adviser1` are different accounts, which confused me in a demo | 1×1 Low | Same generic message on failure | **Reduce**: store and compare usernames in lower case |
| R18 | Manager's resources page when MongoDB is down | The public Help page handles an outage, but the manager's page shows the generic error page | 1×1 Low | Friendly 500 page, details only in the log | **Reduce**: same handling as the public page |
| R19 | "Locked?" column after the lock ends | It shows "Yes" while `locked_until` has a value, so after the 15 minutes until the next login | 1×1 Low | Display only: the login check compares times correctly | **Reduce**: show "Yes" only while the time is in the future |
| R20 | Rate-limit counts kept in memory | Limits reset on restart and are not shared between servers | 1×1 Low | Fine for one server | **Reduce**: Redis storage |
| R21 | Supply-chain attack | A compromised package version could be published | 1×3 Medium | Pinned versions, pip-audit on every push | **Reduce**: hash-pinned requirements (`--require-hashes`), Dependabot |
| R22 | Request titles are not encrypted | The description, replies and notes are encrypted, but the short title is stored as plain text so lists and dashboards can show it; a student may put sensitive words in it ("Struggling with stress") | 1×2 Low | Titles are shown only to the owner and need-to-know advisers, never to the manager; the database files are only readable by the app | **Reduce**: encrypt titles too, or a hint on the form: "Keep the title general; put details in the description" |
| R23 | Differences from the scenario's dataset | No "Awaiting Student" status and no Course field (`02-security-requirements.md` 2.6) | 1×1 Low | The case stays In progress while the adviser waits; Course left out for data minimisation | **Reduce**: add "Awaiting student" (a schema change with a table rebuild for existing databases); add Course only with small-number suppression |
| R24 | Production behind a reverse proxy needs extra code | Behind Nginx, every request appears to come from 127.0.0.1, so per-IP rate limits would treat all users as one | Production only | Documented with the fix | **Reduce**: `ProxyFix` before deployment (`08-deployment-guide.md` 8.6) |

## 5.4 Trade-offs between security, usability and performance

| Decision | Security | Usability | Performance | Why I chose it |
|---|---|---|---|---|
| 300 requests/min per IP overall | Weaker against a flood from one IP | Many students share one campus or library IP, so they are not blocked | Negligible cost | I questioned the number in Milestone 3 and kept it: blocking a whole library would hurt real students more than it would slow an attacker, who is also limited per route |
| 20-minute idle timeout | Protects unattended sessions | A student writing a long request may be logged out | None | OWASP suggests 15–30 minutes; 20 is a middle point for shared computers |
| NIST password rules (length, blocklist, no composition rules or expiry) | Stronger: long passphrases beat short complex passwords | Less password fatigue; Show/Hide button reduces typing errors | Blocklist loaded once into memory | I raised password fatigue myself and set the goal of meeting every row of NIST SP 800-63B |
| Argon2id hashing | Expensive for attackers to guess offline | Invisible | Each login costs a fraction of a second, on purpose | The cost is the point: it is paid once per login by a user but millions of times by an attacker |
| Lockout after 5 failures for 15 minutes | Stops online guessing | An attacker could lock a known account (nuisance) | None | Temporary, not permanent, so the nuisance ends by itself; the manager's reset also clears it |
| Two-factor required for the manager, optional for advisers | Protects the account that controls every other account | Advisers are not forced to install an app | A few seconds per login | The manager's account controls every adviser account and the audit log, so it is the most valuable account to steal; advisers can turn it on, and making it required for them is future work (R3) |
| QR code drawn on the server; raw setup link removed | The secret never goes to an outside service; shown in fewer places | Scan instead of typing 32 characters; Copy button as a backup | A small SVG per setup | I asked for the QR code, then decided the `otpauth://` link was one place too many to show the secret |
| Fernet encryption of request text | A stolen database file is unreadable | Invisible | Text cannot be searched in SQL; small cost per read | Requests are special category data; searching by text was not a requirement |
| A separate SQLite file per role | One breach does not expose every role | Invisible | More files to back up; no cross-file joins | Compartmentalisation was one of my first design decisions |
| Personal data in SQLite, public data in MongoDB | Personal data never leaves the server | Help links editable from the app | Two technologies to run | I proposed the sensitive-versus-shared split myself |
| Small counts shown as "<3" | Prevents re-identification | The manager loses exact small numbers | None | I considered showing exact numbers and kept suppression: with special category data, privacy wins |
| 2000-character limit on a request | Limits stored and processed size | Room for a few paragraphs | Bounded storage | I questioned whether it was too long; 500 would force students to split a complex problem |
| Advisers take cases themselves (pull model) | No single person decides who sees what | A case waits if nobody takes it (R13) | None | Separation of duties, and the manager never needs to read a case |
| Soft delete + retention purge | Records stay for accountability, then go | "Withdraw" is reversible by the service, not lost by mistake | Data kept for a period | UK GDPR storage limitation balanced with accountability |
| Confirmation questions in separate JavaScript files | CSP stays strict (no inline script) | Prevents accidental withdrawals and deactivations | One extra click | My idea in Milestone 6 for withdrawing a request, extended to Remove and Deactivate in Milestone 7; a demo where I deactivated an adviser by mistake showed the question matters, and the audit log showed who did it |
| One generic login message, even for deactivated accounts | No user enumeration | A deactivated user is not told why | None | Security wins here; the manager can explain in person |

## 5.5 Decisions I changed after evaluating them

The design improved by questioning it.

1. **HTTP → HTTPS-only sessions** (Milestone 1): I chose HTTPS with Secure cookies instead of the plain HTTP first suggested.
2. **The manager knows adviser passwords → random temporary passwords** that expire (Milestone 1 design, built in Milestone 7): I questioned why the manager should ever know a staff password.
3. **Plain hash → keyed HMAC** for the MongoDB audit copy (Milestone 2): a plain hash of a few possible values could be guessed.
4. **Two-factor optional for everyone → required for the manager** (Milestone 1 design, built in Milestone 8).
5. **A database file name on the dashboard → removed** (Milestone 5), and later all database names from the Accounts pages (Milestone 8): information disclosure.
6. **Only advisers could be deactivated → students too** (Milestone 8): I found this gap in my own demonstration and judged it a core requirement.
7. **An empty manager overview → a one-page dashboard for every role** (Milestone 8): I argued that a dashboard should bring each role's important information into one place.
8. **A setup key only → QR code plus copyable key, without the raw link** (Milestone 8).

## 5.6 Scalability and performance

The code is modular (one blueprint per area, services for encryption, audit and statistics, one data-access module),
so each part can be replaced without rewriting the others. For one university service on one server the current
design is enough. To scale:

- **Database:** SQLite allows one writer at a time. Many simultaneous advisers would need PostgreSQL; because all SQL
  goes through `db.py` with placeholders, this is a change in one module, plus the schema.
- **Web server:** Gunicorn with several workers behind Nginx, which then needs shared rate-limit storage (Redis, R20)
  and a fixed `STUDENTHUB_SECRET_KEY` so all workers accept the same session cookie.
- **Statistics:** pandas reads the active cases on each visit; at large scale, counts should be cached or computed
  in SQL.
- **Cost of security:** Argon2id and Fernet add a small, deliberate cost per login and per request read; neither was
  noticeable in testing.

## 5.7 Compliance (UK GDPR and Data Protection Act 2018)

| Principle / article | How the artefact meets it | Gap |
|---|---|---|
| Art. 5(1)(c) data minimisation | Registration asks only for what is needed; the manager sees counts, not text; MongoDB holds no personal data | — |
| Art. 5(1)(e) storage limitation | Soft delete, then `purge-closed` after a retention period (default 365 days) | The retention period must be set by the university's policy |
| Art. 5(1)(f) and Art. 32 security | Encryption at rest, access control, audit, HTTPS | R3, R4 |
| Art. 9 special category data | Treated as Restricted: encrypted, need-to-know only | A lawful basis and a DPIA are the university's responsibility |
| Art. 25 data protection by design | Data classification and the storage split were decided before coding | — |
| Art. 4(5) pseudonymisation | The off-site audit copy is a keyed HMAC with no action, user or target | — |
| Transparency | The home page describes the real controls in plain language | A privacy notice page is future work |

## 5.8 Limitations

- No email notifications: students check the site for replies.
- No file uploads, deliberately: they bring malware and storage risks the service does not need.
- English only; accessibility was checked for labels and keyboard use, not with a screen reader.
- Tested on one machine; not load-tested.

## 5.9 Future work (in priority order)

1. Production deployment: Gunicorn, Nginx, a real certificate, keys required at start-up, and Imperva Cloud WAF in front (R1, R4, R5).
2. Required two-factor login or university SSO for advisers (R3).
3. An urgent flag for students and crisis contacts on the new-request page (R13).
4. Release and reassignment of cases using metadata only (R14).
5. Alerts on unusual viewing patterns and periodic access reviews (R2).
6. Email notifications without case text ("You have a new reply").
7. Shared rate-limit storage and PostgreSQL for scale (5.6).

**Third-party solutions for production.** Each was chosen for a named risk, not as a general add-on:

| Solution | Type | Addresses | Note |
|---|---|---|---|
| Imperva Cloud WAF with DDoS protection | Security, in front of the app | R1; a second layer against injection and XSS | Can be the university's existing edge protection |
| Imperva DAM (Database Activity Monitoring) | Security, at the database | R2, R10 | Needs a database server: after the move to PostgreSQL |
| One Identity Safeguard (PAM): Privileged Passwords and Privileged Sessions | Security: privileged access management | R4, R10, R2 (administrators); makes the Toad access path safe | Vaults and rotates the production secrets and admin passwords; records server and database admin sessions |
| Quest Foglight | Operations: database performance and health monitoring | Availability, early warning of overload (R1); capacity planning (5.6) | Needs a database server |
| Quest Toad | Database administration | Controlled schema changes (R23) | A privileged tool: named administrators only, through PAM, every change through a reviewed script |

## 5.10 Reflection

Before this module I thought of security as something added at the end. Building this app milestone by
milestone showed me that most of the important decisions came before any code: deciding which data was sensitive
decided where it was stored, and the STRIDE model decided what had to be tested. Writing tests for attacks, not
only for features, changed how I worked: when my own typing removed the access check from the manager's
dashboard, a test caught it before it reached GitHub. Some of the best improvements came from asking simple
questions during demonstrations, such as what happens if two advisers take the same case or if I log in as
someone else without logging out. I also made process mistakes, such as an accidental force push and a pull
request opened against the wrong branch, and learned to recover from them and to check the base branch every time.
If I did it again, I would write the threat model and the test for each threat before the code, and I would
build the deployment set-up earlier rather than leaving it as future work.
