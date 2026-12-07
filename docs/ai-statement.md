# Generative AI use statement

I used generative AI (Claude, by Anthropic) throughout this assessment, as a tutor and as a coding assistant.
I developed the initial project idea and research direction, with Claude subsequently assisting in refining and
developing the plan.

**I used generative AI to:**

1. **Learn the concepts** behind the controls I used, such as CSP, HSTS, CSRF, Argon2id, Fernet encryption,
   IDOR, STRIDE, TOTP and the testing tools (pytest, Bandit, pip-audit and OWASP ZAP), through explanations,
   line-by-line walkthroughs of code and concept checks after milestones.
2. **Plan the work:** the milestone plan, the Git workflow and the architecture diagram, built around my own
   design decisions, which are recorded in the AI use log. Examples: one SQLite database per role; personal data
   in SQLite and only public data in MongoDB; HTTPS-only sessions with a 20-minute timeout; temporary passwords
   that expire; required two-factor login for the manager; the Show/Hide password button; confirmation
   questions; student deactivation; dashboards for every role; and the QR code.
3. **Produce reference code and tests.** Claude wrote and tested reference code for each milestone and, from
   Milestone 4, packs built from my own files. I **copied** much of this code into my repository after reviewing
   it, mainly templates, CSS, tests and the Milestone 4–7 modules. I **typed** key parts myself:
   - Milestones 1–3: the first test file (`tests/test_app.py`, later renamed `tests/test_m1_skeleton.py`),
     `tests/conftest.py`, `db.py`, `mongo.py`, `app.py`, `extensions.py`, `security.py`, `errors.py` and
     `tests/test_m3_security.py`;
   - Milestones 5–7: the ownership check `own_case_or_403`, the adviser need-to-know check `adviser_case_or_403`
     and the 24-hour expiry `temporary_password_expired`;
   - Milestone 8: the database upgrade for older databases, `Student.is_active`, the login check for deactivated
     accounts, `toggle_student`, the manager dashboard, `dashboards.py`, the `/dashboard` route, `mfa.py`
     (including `code_is_valid` and the QR code lines), `static/copy.js`, `end_current_session` and the two-factor code rate limit.
4. **Draft documentation.** Claude drafted the README, the test plan and the documents in `docs/` from my
   decisions, code and log. I checked every claim against the code and corrected many details. I rewrote in my own words the
   scenario summary (1.1), the business-goal summary (1.10) and objectives BO1 and BO3, and gave my own reasons for
   the storage split (2.1) and the case statuses (2.6); the other sections, including the reflection, are Claude's
   drafts built from my own experiences and decisions, which I reviewed and edited. Each document states at
   the top that it was drafted with AI assistance.
5. **Find and fix problems,** such as a failing CI run, a Referrer-Policy setting that broke HTTPS forms, a wrong
   pull-request base, an accidental force push, and gaps in my own code that the tests caught.

**What I did myself:** the design decisions recorded in the AI use log, including several that changed Claude's
first suggestions (HTTPS instead of HTTP, temporary passwords instead of the manager knowing them, a keyed HMAC
instead of a plain hash, removing the setup link); finding problems through my own questions and demonstrations
(the race between two advisers, students who could not be deactivated, the missing logout record when switching
accounts); running and checking all tests, Bandit and pip-audit before each commit; every commit, pull request,
merge and release tag; the MongoDB Atlas set-up (least-privilege user, IP allow-list, password rotation); the
manual testing and demonstrations; and the final review of every document.

**Evidence:** `docs/ai-use-log.md` records each session (date, what I asked, what Claude produced, what I did
myself). Dated screenshots of the conversations are in `docs/ai-evidence/`, with passwords, connection strings
and two-factor keys removed.

## Reference

Anthropic. (2026). *Claude* (Opus 5.5 version) [Large language model]. https://claude.ai
