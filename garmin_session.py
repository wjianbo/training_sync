"""Encrypted, rotating Garmin DI session; no plaintext token files."""
import contextlib
import json
import os
import tempfile
from pathlib import Path
from cryptography.fernet import Fernet

TOKEN_FIELDS = ("di_token", "di_refresh_token", "di_client_id")

def validate_token(raw):
    value = json.loads(raw)
    if not isinstance(value, dict) or any(
        not isinstance(value.get(k), str) or not value[k] for k in TOKEN_FIELDS
    ):
        raise ValueError("Incomplete Garmin DI session")
    return {k: value[k] for k in TOKEN_FIELDS}

def encrypt_token(raw, key):
    return Fernet(key).encrypt(json.dumps(validate_token(raw)).encode())

def write_encrypted(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".session-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

@contextlib.contextmanager
def session(path, key, factory=None):
    """Persist a usable rotated token even if a later API call fails."""
    path = Path(path)
    original = validate_token(Fernet(key).decrypt(path.read_bytes()))
    if factory is None:
        from garminconnect import Garmin
        factory = lambda: Garmin(retry_attempts=0)
    garmin = factory()
    try:
        garmin.login(json.dumps(original))
        yield garmin
    finally:
        try:
            current = validate_token(garmin.client.dumps())
        except (ValueError, TypeError, AttributeError):
            # Never replace the previous state with cleared/incomplete tokens.
            current = None
        if current is not None and current != original:
            write_encrypted(path, encrypt_token(json.dumps(current), key))
