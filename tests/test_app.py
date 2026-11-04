"""Automated tests. Run with: python -m pytest -v"""
import pytest
from app import app as flask_app, DATA_DIR


@pytest.fixture
def client():
    # Test mode: if something breaks, Flask shows the real error, not a polite error page
    flask_app.config.update(TESTING=True)       
    # builds a browser simulation to test the Flask application and takes care of cleanup automatically.
    with flask_app.test_client() as test_client: 
        yield test_client


def test_home_page_loads(client):                # The simulated browser is received by a pytest test function via the `client` fixture. 
    response = client.get("/")                   # By entering the address and hitting Enter, the fictitious browser goes to the home page. response contains what was returned.
    assert response.status_code == 200
    assert b"Student Support" in response.data   # b"" = bytes, the format in which the page arrives


# SR17: Ensures tests use development data and never access production files.
def test_development_data_is_kept_apart():
    assert flask_app.config["ENV_NAME"] == "development"
    assert DATA_DIR.endswith("development")


# SR6, SR16: cookie only over HTTPS, hidden from JavaScript, 20-minute idle timeout
def test_session_cookie_is_https_only():
    assert flask_app.config["SESSION_COOKIE_SECURE"] is True
    assert flask_app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert flask_app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() == 20 * 60