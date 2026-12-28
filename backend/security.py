"""Auth: PBKDF2 password hashing + signed session cookie (itsdangerous)."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from itsdangerous import BadSignature, URLSafeTimedSerializer

from .config import settings

SESSION_COOKIE = "vm_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 days


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"pbkdf2_sha256${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 200_000)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


_serializer = URLSafeTimedSerializer(settings.secret_key, salt="vm-session")
_oauth_serializer = URLSafeTimedSerializer(settings.secret_key, salt="vm-oauth-state")


def make_session_token(user_id: int) -> str:
    return _serializer.dumps({"uid": user_id})


def read_session_token(token: str) -> int | None:
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
        return int(data.get("uid"))
    except (BadSignature, Exception):
        return None


def make_oauth_state(user_id: int, provider: str) -> str:
    return _oauth_serializer.dumps({"uid": user_id, "provider": provider})


def read_oauth_state(token: str) -> dict | None:
    try:
        return _oauth_serializer.loads(token, max_age=600)
    except Exception:
        return None


def random_state() -> str:
    return secrets.token_urlsafe(24)


def token_fingerprint(token: str) -> str:
    """Short, non-reversible display id for a token (never show the token itself)."""
    if not token:
        return ""
    return hashlib.sha256(token.encode()).hexdigest()[:10]


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
