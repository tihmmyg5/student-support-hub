# 6. Development process: Secure SDLC, branching and continuous integration

> **Authorship:** drafted with the help of Claude (Anthropic) from my Git history and AI use log, then checked
> against the repository and edited by me. See `ai-statement.md`.

**Contents:** 6.1 Secure SDLC phases and evidence · 6.2 Branching strategy · 6.3 Milestones and releases · 6.4
Commit conventions · 6.5 Continuous integration · 6.6 Code quality · 6.7 What went wrong and what I learned

## 6.1 Secure SDLC phases and where the evidence is

| Phase | What I did | Evidence |
|---|---|---|
| Requirements | Business objectives, stakeholders, functional requirements by role, business rules | `01-business-and-functional-requirements.md` |
| Planning | Milestone plan, scope freeze on 28 November, preliminary threat analysis in the architecture diagram | `docs/architecture.drawio` (page 2), 6.3 |
| Security requirements | Data classification, misuse cases, SR1–SR24 derived from needs and threats | `02-security-requirements.md` |
| Design | Architecture with trust boundaries, data flow diagram, STRIDE threat model, storage split by sensitivity | `docs/architecture.drawio`, `03-threat-model.md` |
| Implementation | 8 milestones, each adding features and their controls together; well-tested libraries for security-critical work | Code, `06-development-process.md` 6.3 |
| Verification | 100 automated tests, Bandit, pip-audit and OWASP ZAP; manual demonstrations of every role | `test-plan.md`, GitHub Actions, `docs/zap/` |
| Release | Pull requests `develop` → `main` after green CI; annotated tags `v0.1.0` to `v1.0.0` | GitHub pull requests and tags |
| Deployment | Secure server and database set-up plan, with the code changes production still needs | `08-deployment-guide.md` |
| Maintenance and evaluation | Residual risk register, trade-offs, future work; threats added as they were found | `05-evaluation.md`, `03-threat-model.md` 3.5 |

Security was not a phase at the end: the threat model was updated as features were added (`03-threat-model.md`
3.5), and every milestone added its security tests together with its features ("shift left").

## 6.2 Branching strategy

```mermaid
gitGraph
    commit id: "M1 skeleton"
    branch develop
    checkout develop
    branch feature/ci
    commit id: "CI checks"
    checkout develop
    merge feature/ci id: "PR #1"
    branch feature/database
    commit id: "db.py, mongo.py"
    checkout develop
    merge feature/database id: "PR #2"
    checkout main
    merge develop tag: "v0.2.0"
    checkout develop
    branch feature/release
    commit id: "dashboards, 2FA"
    checkout develop
    merge feature/release id: "PR #15"
    checkout main
    merge develop tag: "v1.0.0"
```

*(Simplified: milestones 3–7 followed the same pattern.)*

| Branch | Purpose | Rule I followed |
|---|---|---|
| `main` | Released, working versions only | Changes only through a pull request from `develop` after CI passes; every merge is tagged (SR21) |
| `develop` | Integration of finished milestones | Changes only through a pull request from a feature branch after CI passes |
| `feature/<name>` | One milestone (`feature/ci`, `feature/database`, `feature/auth`, `feature/cases`, `feature/adviser`, `feature/admin`, `feature/release`, `feature/docs`) | Created from an up-to-date `develop`; deleted locally and on GitHub after merging, then `git fetch --prune` |

Release routine for every milestone: feature branch → pull request to `develop` (check the base) → pull request
`develop` → `main` → `git pull` on `main` → run the tests → annotated tag → push the tag → back to `develop` →
delete the feature branch.

## 6.3 Milestones and releases

| Milestone | Tag (date) | What it added | Main SRs | Tests |
|---|---|---|---|---|
| M1 Skeleton | v0.1.0 (4 Nov) | Flask app, per-role database plan, HTTPS-only session, first tests, CI | SR6, SR13, SR14, SR16, SR17 | 3 |
| M2 Data layer | v0.2.0 (30 Nov) | Four SQLite files, append-only audit table, MongoDB Atlas with a least-privilege user | SR1, SR10, SR15, SR24 | 10 |
| M3 Security baseline | v0.3.0 (1 Dec) | Talisman headers, CSP, HSTS, CSRF, rate limits, friendly error pages | SR4, SR11, SR16, SR19 | 14 |
| M4 Accounts | v0.4.0 (1 Dec) | Registration, login, lockout, roles, Argon2id, NIST policy, hash-chained audit log | SR3, SR5, SR6, SR7, SR10 | 48 |
| M5 Student requests | v0.5.0 (3 Dec) | Create, read, update and withdraw requests; Fernet encryption; ownership checks | SR2, SR8, SR12, SR22 | 56 |
| M6 Adviser casework | v0.6.0 (5 Dec) | Queue, take a case, replies, internal notes, status and priority; race fix | SR8, SR9, SR10 | 67 |
| M7 Service manager | v0.7.0 (5 Dec) | Adviser accounts with temporary passwords, statistics, audit log viewer, help resources, retention purge | SR18, SR22, SR23, SR24 | 85 |
| M8 Release | v1.0.0 (6 Dec) | Dashboards for every role, student deactivation, required two-factor login for the manager with a QR code, account-switching fix | SR6, SR10, SR20, SR22 | 100 |
| Documentation | v1.0.1 | README, documents in `docs/`, ZAP scan, AI statement and evidence, two-factor rate limit | SR19 | 100 |

At `v1.0.0` the history held 52 commits (22 `feat`, 8 `test`, 13 `docs`, 4 `fix`, 4 `chore`, 1 `style`) on 11
different days, plus the merge commits of the pull requests.

## 6.4 Commit conventions

- **Type prefix** (Conventional Commits): `feat`, `fix`, `test`, `docs`, `chore`, `style`.
- **One logical change per commit**, each passing the tests, so the history can be read and any commit reverted.
- **SR references in the message body** explain *why* the change matters, for example
  `fix: logging in as another account ends and records the old session` with "(SR10) … (SR6) … (SR7)".
- **Honesty in the history:** where I copied code from a tested pack, the AI use log says so; where I typed it,
  the commit body says "Typed by me".

## 6.5 Continuous integration

`.github/workflows/ci.yml` runs on every push and every pull request to `develop` and `main`:

1. Install the pinned packages (`requirements.txt`).
2. `python -m pytest -v`: the 100 automated tests (MongoDB replaced by mongomock, so CI never needs the Atlas password).
3. `bandit -r . -x ./tests`: static analysis of my code (SAST).
4. `pip-audit -r requirements.txt`: known vulnerabilities in the packages (SCA).

A pull request was merged only when all three passed. A failed run on my first database pull request (missing
`pymongo` in `requirements.txt`) showed the value of running the same checks in a clean environment.

## 6.6 Code quality

- **Modular:** one blueprint per area (`auth`, `mfa`, `cases`, `adviser`, `admin`, `resources`, `errors`), separate
  services (`crypto.py`, `audit.py`, `stats.py`, `dashboards.py`) and one data-access module per store (`db.py`,
  `mongo.py`).
- **Commented for a reader:** every module starts with a docstring saying what it does and which SRs it implements;
  comments explain *why*, not only *what*.
- **Configuration, not code, for secrets and environments** (SR13, SR17).
- **Defensive by default:** the base role class refuses everything; database `CHECK` constraints repeat the
  server-side allow-lists as a second barrier.

## 6.7 What went wrong and what I learned

| Problem | What I did | Lesson |
|---|---|---|
| A push was rejected because my token lacked the `workflow` scope | Created a token with the right scope | Read the error message; least privilege applies to tokens too |
| An accidental force push | Recovered the commits myself and amended a message to keep the history accurate | Never force-push a shared branch; check before pushing |
| A pull request opened against the wrong base branch | Noticed the wrong base before merging and corrected it so the change went to `develop` first | Always check base and compare before creating a PR |
| The MongoDB password contained URL-reserved characters, which broke the connection string | Rotated it to a long alphanumeric password; set the URI only with `read -s` in the Terminal | Secrets need handling rules, not just strength |
| A copied template was an older version | Found it in the browser, copied the right file and committed a `fix:` with the reason | Check the result in the running app, not only the tests |
