"""
crypto.py - encrypt case text before it is saved, decrypt it when an allowed user reads it.
Fernet = AES encryption + an HMAC check, so the text can neither be read nor quietly changed.
The key lives in an environment variable or in instance/<env>/secret.key - never in code or Git.
"""
import os

from cryptography.fernet import Fernet
from flask import current_app


def _fernet():
    key = os.environ.get("STUDENTHUB_FERNET_KEY")
    if not key:
        path = current_app.config["FERNET_KEY_FILE"]
        if not os.path.exists(path):
            with open(path, "wb") as key_file:
                key_file.write(Fernet.generate_key())
            os.chmod(path, 0o600)                 # only your Mac user account can read it
        with open(path, "rb") as key_file:
            key = key_file.read()
    return Fernet(key)


def encrypt(text):
    """Plain text in, unreadable token out (safe to store in the database)."""
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token):
    return _fernet().decrypt(token.encode()).decode()
