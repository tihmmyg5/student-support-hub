"""
extensions.py - the third-party security extensions, created once here.
app.py connects them to the app; other files import them from here.
Keeping them in one place avoids circular imports (two files importing each other).
"""
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager
from flask_talisman import Talisman
from flask_wtf.csrf import CSRFProtect

csrf = CSRFProtect()                       # Flask-WTF: a CSRF token on every POST form
talisman = Talisman()                      # security headers: CSP, HSTS, frame and referrer rules
limiter = Limiter(                         # rate limits per IP address (slows guessing and floods)
    key_func=get_remote_address,
    default_limits=["300 per minute"],
    storage_uri="memory://",               # fine for one server; Redis for several (see report)
)
login_manager = LoginManager()             # Flask-Login: who is logged in, on every request
