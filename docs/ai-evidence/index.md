# AI evidence (appendix)

| File | Date | What it shows |
|---|---|---|
| 2026-11-03_i-code-every-line.png | 2026-11-03 | At the start I told Claude I would code every line and keep control of the architecture, data structure and databases; later I also copied tested packs for parts of the code, as my AI statement explains. |
| 2026-11-03_owasp-20min-timeout.png | 2026-11-03 | I chose the 20-minute idle timeout after checking the OWASP session management guidance. |
| 2026-11-04_test-file-explained-line-by-line.png | 2026-11-04 | Claude explained tests/test_app.py line by line; I then typed the file myself and wrote my own comments. |
| 2026-11-04_build-on-existing-design-1.png, 2026-11-04_build-on-existing-design-2.png | 2026-11-04 | I instructed Claude to build on my existing design rather than start again, while meeting all the requirements of the assessment brief; the second image shows the plan I approved. |
| 2026-11-04_first-green-ci-run.png | 2026-11-04 | My first GitHub Actions run with all checks green (pytest, Bandit, pip-audit) before I merged pull request #1. |
| 2026-11-06_challenged-fr5-self-assignment.png | 2026-11-06 | I questioned why advisers assign cases to themselves (FR5) instead of the manager; Claude explained the separation-of-duties reason and the weaknesses, which I recorded for my evaluation. |
| 2026-11-06_option-a-forced-password-change.png | 2026-11-06 | I pointed out that the manager would know the adviser's temporary password and that handing it over by hand was not effective enough; this led to the forced password change at first login (Option A). |
| 2026-11-06_suggested-auto-generated-passwords.png | 2026-11-06 | I suggested auto-generating the temporary password, as in my Password Security Lab, so the manager never chooses a weak one. |
| 2026-11-07_login-dropdown-suggestion.png | 2026-11-07 | I noticed the login page reset to Student after an adviser's expired password; the form now keeps the chosen role and username. |
| 2026-12-05_race-condition-two-advisers.png | 2026-12-05 | I asked what happens if two advisers take the same case at once; this exposed a false success message and audit row, which was fixed with a read-back and a test. |
| 2026-12-05_exact-counts-vs-small-number-suppression.png | 2026-12-05 | I proposed showing exact counts by category; after weighing re-identification of students (UK GDPR Art. 9) I decided to keep small-number suppression (SR18). |
| 2026-12-06_account-switching-audit-gap.png | 2026-12-06 | I noticed I could log in as another account while logged in as the manager and asked if it was secure; this found a missing logout row in the audit log, which was fixed. |
