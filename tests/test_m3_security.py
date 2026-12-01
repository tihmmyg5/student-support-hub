"""Milestone 3: the security baseline (headers, HTTPS, safe errors)."""
from app import app as flask_app


def test_security_headers_are_sent(client):
    headers = client.get("/").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert headers["Strict-Transport-Security"].startswith("max-age=31536000")
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Referrer-Policy"] == "same-origin"
    assert headers["Cache-Control"] == "no-store"


def test_plain_http_is_redirected_to_https():
    plain = flask_app.test_client()                       # no HTTPS header this time
    response = plain.get("/")
    assert response.status_code == 302
    assert response.headers["Location"].startswith("https://")


def test_request_size_is_limited():
    assert flask_app.config["MAX_CONTENT_LENGTH"] == 1024 * 1024


def test_unknown_page_shows_friendly_error(client):
    response = client.get("/no-such-page")
    assert response.status_code == 404
    assert b"That page does not exist." in response.data
    assert b"Traceback" not in response.data