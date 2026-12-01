"""
security.py - the security baseline every request goes through.
Third-party libraries do the heavy lifting (they are tested by thousands of projects):
  Flask-Talisman -> security headers (CSP, HSTS, no framing)
  Flask-WTF      -> CSRF tokens
  Flask-Limiter  -> rate limits
This file configures them and adds the 1 MB request limit.
"""
from extensions import csrf, limiter, talisman

# Content Security Policy: the browser may only load code and styles from us
# (plus Google Fonts). Injected <script> tags from anywhere else are blocked.
CSP = {
    "default-src": "'self'",
    "style-src": ["'self'", "https://fonts.googleapis.com"],
    "font-src": "https://fonts.gstatic.com",
    "img-src": ["'self'", "data:"],
    "form-action": "'self'",
    "frame-ancestors": "'none'",
    "base-uri": "'self'",
    "object-src": "'none'",
}


def no_store(response):
    """Do not keep pages with case data in the browser cache."""
    response.headers["Cache-Control"] = "no-store"
    return response


def init_security(app):
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024          # refuse requests over 1 MB
    talisman.init_app(
        app,
        force_https=True,                                    # http:// is redirected to https://
        strict_transport_security=True,                      # HSTS: browser remembers "HTTPS only"
        strict_transport_security_max_age=31536000,          # one year
        content_security_policy=CSP,
        frame_options="DENY",                                # no clickjacking in a hidden frame
        referrer_policy="same-origin",                       # Referer only on our own pages: Flask-WTF
                                                             # checks it on HTTPS (CSRF), other sites see nothing
        session_cookie_secure=True,
        session_cookie_http_only=True,
    )
    csrf.init_app(app)
    limiter.init_app(app)
    app.after_request(no_store)