"""
conftest.py - shared test set-up. pytest loads this file automatically.
Every test gets a fresh set of throwaway database files, never the real ones.
Run all tests with:  python -m pytest -v
"""
import mongomock
import pytest

import db
from app import app as flask_app
from extensions import limiter


@pytest.fixture
def client(tmp_path):
    # Test mode: crashes show the real Python error to pytest (for me to fix),
    # instead of the polite error page real users see
    flask_app.config.update(
        TESTING=True,
        # Tests use throwaway databases, never the development or production files
        DATABASES={name: str(tmp_path / f"{name}.db")
                   for name in ("students", "advisers", "admins", "casework")},
    )
    # A fake, in-memory MongoDB (mongomock): tests never touch Atlas or need its password
    flask_app.extensions["mongo_client"] = mongomock.MongoClient()
    with flask_app.app_context():
        db.init_db()                       # build the tables in the throwaway files

    # builds a browser simulation to test the Flask application and takes care of cleanup automatically.
    with flask_app.test_client() as test_client:
        test_client.environ_base["HTTP_X_FORWARDED_PROTO"] = "https"   # look like HTTPS (Talisman)
        yield test_client