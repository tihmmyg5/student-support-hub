# 8. Deployment guide: secure server and database set-up

> **Authorship:** drafted with the help of Claude (Anthropic) from my code and configuration, then checked against
> the code and edited by me. See `ai-statement.md`.

**Status:** the artefact runs in **development** (Flask's built-in server with a self-signed certificate). I have
not deployed it to a production server; this guide is the deployment plan, checked against the code, and it names
the code changes production still needs (8.6).

**Contents:** 8.1 Target architecture · 8.2 Server preparation · 8.3 Secrets · 8.4 Databases · 8.5 Running the app ·
8.6 Code changes needed before production · 8.7 Operations · 8.8 Optional containerisation

## 8.1 Target architecture

```
Internet ──HTTPS (Let's Encrypt, TLS 1.2+)──► Nginx (reverse proxy, port 443)
                                               └─HTTP on 127.0.0.1:8000─► Gunicorn (3 workers) ─► Flask app
                                                                            ├─► SQLite files in instance/production/ (chmod 700)
                                                                            └─TLS─► MongoDB Atlas (IP allow-list = this server only)
```

Only Nginx is reachable from the internet. Gunicorn listens on `127.0.0.1`, so nobody can bypass Nginx or forge the
headers it adds.

## 8.2 Server preparation (Ubuntu LTS)

1. Apply security updates and enable automatic updates (`unattended-upgrades`).
2. Create a dedicated user with no login shell to run the app: `sudo adduser --system --group studenthub`.
3. Firewall: allow only SSH (from the university network) and 443/80: `sudo ufw allow 443`, `sudo ufw allow 80`,
   `sudo ufw enable`.
4. SSH with keys only (`PasswordAuthentication no`).
5. Install Python 3.12, then the app as that user in a virtual environment:
```bash
python3.12 -m venv /srv/studenthub/venv
/srv/studenthub/venv/bin/pip install -r requirements.txt gunicorn
```

## 8.3 Secrets (SR13, SR17)

Generate each secret once, on the server, and store them in a root-owned environment file
(`/etc/studenthub.env`, `chmod 600`), never in Git:

```bash
python -c "import secrets; print(secrets.token_hex(32))"                                # STUDENTHUB_SECRET_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # STUDENTHUB_FERNET_KEY
python -c "import secrets; print(secrets.token_hex(32))"                                # STUDENTHUB_AUDIT_KEY (hex)
```

```
STUDENTHUB_ENV=production
STUDENTHUB_SECRET_KEY=...
STUDENTHUB_FERNET_KEY=...
STUDENTHUB_AUDIT_KEY=...
MONGODB_URI=mongodb+srv://<least-privilege user>:<password>@<cluster>/
```

The **Fernet key must be backed up separately from the databases** (for example in the university's password
vault): without it the encrypted requests cannot be read; stored together with them it protects nothing.

## 8.4 Databases

**SQLite (personal data):**
- `flask --app app init-db` with `STUDENTHUB_ENV=production` creates `instance/production/` and the four files.
- `chmod 700 instance/production` and owner `studenthub`, so only the app user can read the files.
- Back up the four files nightly to encrypted storage; test a restore each term.

**MongoDB Atlas (public resources and the audit copy):**
- A separate `supporthub_production` database (the app chooses it from `STUDENTHUB_ENV`).
- A database user with **readWrite on that database only** (least privilege), a long random alphanumeric password.
- Network access: **only the server's public IP**, never `0.0.0.0/0`.
- TLS is on by default for `mongodb+srv://` connections.
- `flask --app app seed-resources` once.

**Service manager account:** `flask --app app create-admin`, then log in and set up two-factor login at once.

## 8.5 Running the app

**Gunicorn as a systemd service** (`/etc/systemd/system/studenthub.service`):

```ini
[Service]
User=studenthub
WorkingDirectory=/srv/studenthub/app
EnvironmentFile=/etc/studenthub.env
ExecStart=/srv/studenthub/venv/bin/gunicorn -w 3 -b 127.0.0.1:8000 app:app
Restart=on-failure
NoNewPrivileges=true
```

**Nginx** terminates HTTPS with a Let's Encrypt certificate (`certbot --nginx`), redirects HTTP to HTTPS and passes
the client's address and scheme to Gunicorn:

```nginx
server {
    listen 443 ssl;
    server_name support.example.ac.uk;          # the real host name
    # ssl_certificate and ssl_certificate_key lines are added by certbot --nginx
    client_max_body_size 1m;                    # same 1 MB limit as the app (SR11)
    server_tokens off;                          # do not reveal the Nginx version (ZAP finding)

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

server {                                        # plain HTTP: redirect everything to HTTPS
    listen 80;
    server_name support.example.ac.uk;
    return 301 https://$host$request_uri;
}
```

## 8.6 Code changes needed before production

These came out of writing this guide; they are recorded as residual risks in `05-evaluation.md`.

| Change | Why | Risk if skipped |
|---|---|---|
| Wrap the app in Werkzeug's `ProxyFix(app.wsgi_app, x_for=1, x_proto=1)` | Behind Nginx every request comes from `127.0.0.1`; without it the rate limits (SR19) would count all users as one address | One user's failed logins could block everyone, or the limits would be useless |
| Refuse to start in production without `STUDENTHUB_FERNET_KEY` and `STUDENTHUB_AUDIT_KEY`, as the app already does for the session key | Today it would quietly create key files next to the data | Keys stored beside the databases (R4) |
| Rate-limit storage in Redis (`storage_uri="redis://..."`) | Gunicorn's 3 workers each keep their own count in memory | Limits three times weaker, reset on restart (R20) |
| Do not use `python app.py` | `app.run()` with `ssl_context="adhoc"` is for development | Development server in production (R5) |

## 8.7 Operations

| Task | How | Requirement |
|---|---|---|
| Retention | A daily cron job: `flask --app app purge-closed --days 365` (period set by the university's policy) | SR22, UK GDPR Art. 5(1)(e) |
| Audit integrity | The manager checks the two audit checks on the dashboard; any ALERT is investigated | SR10 |
| Patching | `pip-audit -r requirements.txt` monthly and on every change (already in CI); update pinned versions through a pull request | SR14 |
| Monitoring | Failed logins in the last 24 hours on the dashboard; Gunicorn and Nginx logs kept for 90 days, without request bodies | SR10, SR11 |
| Key rotation | Session key: change and restart (everyone logs in again). Fernet: `MultiFernet` re-encryption is future work | SR12, SR13 |
| Incident response | Deactivate affected accounts (immediate), rotate keys and the Atlas password, report to the university's DPO within the UK GDPR 72-hour window if personal data is affected | UK GDPR Art. 33 |

## 8.8 Optional: containerisation

The scenario lists containerisation as optional. A Docker image would contain the code and the pinned packages
only; secrets would come from the environment (or Docker secrets) and `instance/production/` would be a mounted
volume, so no personal data or key is ever built into an image. I did not build a container for this submission;
it is future work.
