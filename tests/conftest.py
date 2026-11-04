"""
conftest.py - shared test set-up. pytest loads this file automatically.
Run all tests with:  python -m pytest -v
"""
import pytest

from app import app as flask_app


@pytest.fixture
def client():
    # Test mode: if something breaks, Flask shows the real error, not a polite error page
    flask_app.config.update(TESTING=True)
    # builds a browser simulation to test the Flask application and takes care of cleanup automatically.
    with flask_app.test_client() as test_client:
        yield test_client