# 7. Working with data, and ethical and professional practice

> **Authorship:** drafted with the help of Claude (Anthropic) from my code and decisions, then checked against
> the code and edited by me. See `ai-statement.md`.

**Contents:** 7.1 How the app manipulates and analyses data · 7.2 Ethical considerations · 7.3 Professional practice

## 7.1 How the app manipulates and analyses data

The service produces data the manager needs for planning, so the app turns raw records into safe summaries using
standard libraries and SQL.

| Task | Library / technique | Where | What it shows about the data |
|---|---|---|---|
| Cases by category and status | **pandas**: `read_sql_query` loads only the two columns needed; `crosstab` builds a category × status table; `where` replaces counts under 3 with "<3" | `stats.py` case_counts, shown on the manager's dashboard and `/admin/stats` | Demand per support area, without identifying any student (SR18) |
| Dashboards for each role | **SQL aggregation** with `COUNT(*)`, filters by role, and ordering by priority with a `CASE` expression | `dashboards.py`, `admin.py` home | A student's requests by stage; an adviser's workload most urgent first; the service's state for the manager |
| Security monitoring | SQL count of `login_failed` events in the last 24 hours; integrity checks over the whole audit log | `admin.py` home, `audit.py` verify_chain, verify_offsite | Signs of password guessing; proof the log has not been changed |
| Data integrity | **hashlib** (SHA-256 hash chain) and **hmac** (HMAC-SHA256 off-site copy) | `audit.py` | Any change to a past audit row is detected |
| Data protection | **cryptography** (Fernet) encrypts text before storage and decrypts it only for allowed users | `crypto.py` | Restricted data is unreadable at rest |
| Data quality | Server-side allow-lists and lengths, repeated as `CHECK` constraints in the database | `cases.py`, `auth.py`, `schema.sql` | Only valid categories, statuses and priorities are stored, so the counts are reliable |
| Schema evolution | `PRAGMA table_info` + `ALTER TABLE ADD COLUMN` upgrades an older database without losing data | `db.py` upgrade_existing_tables | Existing student records keep working when a column is added (tested) |
| Retention | Date arithmetic in UTC selects closed requests older than the retention period | `app.py` purge-closed | Data is kept only as long as needed |

**Why pandas and small-number suppression.** Counting by category and status is a two-dimensional summary, which
pandas does in one readable step. The ethical point is in the last step: with special category data, a cell
showing "1" in *Disability / Open* could identify a student in a small cohort, so counts under 3 are hidden
(statistical disclosure control). Withdrawn requests are excluded so the table reflects current demand.
I considered showing exact counts, which would be more useful for planning, but kept suppression because with special category data protecting each student's privacy matters more than an exact small number.

**Limits.** The analysis is descriptive (counts), which is what the manager needs. Trends over time, average time
to close a request, or demand per term would be useful future work; they could be computed from `created_at` and
`closed_at` with pandas in the same way, still with suppression.

## 7.2 Ethical considerations

| Principle | How the design responds | Remaining concern |
|---|---|---|
| **Duty of care to vulnerable students** | Requests about health, disability and money are treated as Restricted data; the Help page offers support at any time | An urgent request waits in a first-come queue until an adviser takes it (R13); crisis contacts on the new-request page are future work |
| **Privacy by design** (UK GDPR Art. 25) | Storage split by sensitivity decided before coding; the manager sees counts, never text; no personal data in the cloud | The university must still carry out a Data Protection Impact Assessment |
| **Fairness and accessibility** | Labelled form fields (WCAG 1.3.1), readable fonts (Atkinson Hyperlegible), Show/Hide password, plain-language messages, no CAPTCHA puzzles | Not yet tested with a screen reader; English only |
| **Transparency** | The home page describes the real security controls in plain language; the audit log records what staff do | A privacy notice page is future work |
| **Proportionality** | The manager has oversight without reading private requests; advisers see only their specialism | Advisers can read every waiting request in their specialism (R2) |
| **Least harm in errors** | Withdraw and deactivate instead of delete; confirmation questions; generic error pages | A deactivated user is not told why (a security choice that costs some clarity) |
| **Honesty about AI use** | All AI assistance is declared, labelled at the top of each document and evidenced (`ai-statement.md`, `ai-use-log.md`, `ai-evidence/`) | — |

## 7.3 Professional practice

- **Standards:** OWASP Top 10, OWASP ASVS and Cheat Sheets, NIST SP 800-63B, NCSC guidance, UK GDPR and the
  Data Protection Act 2018 are cited where each control is justified (`02-security-requirements.md`).
- **Professional codes:** the BCS Code of Conduct asks members to act in the public interest, with due care and
  within their competence. In this project that meant protecting students' data first, testing before every
  merge, recording residual risks honestly instead of hiding them, and declaring AI use.
- **Secure handling of secrets during development:** the MongoDB password was rotated after an accidental
  disclosure, connection strings are entered with `read -s` so they never appear on screen or in shell history,
  and screenshots for the AI evidence are redacted.
- **Accountability for my own code:** where tests or demonstrations found my mistakes (a missing access check,
  the account-switching gap), I fixed them in separate, explained commits rather than hiding them.
