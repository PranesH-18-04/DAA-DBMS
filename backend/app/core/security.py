import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt
from fastapi import Request

from app.core.config import Settings

AUTH_COOKIE_NAME = "pw_access_token"
CSRF_COOKIE_NAME = "pw_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

SEEDED_DEMO_EMAILS: frozenset[str] = frozenset(
    {"faculty@placewise.edu", "tpo@placewise.edu"}
    | {f"student{i:02d}@placewise.edu" for i in range(1, 31)}
)


def hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(*, subject: str, role: str, settings: Settings) -> str:
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


def generate_csrf_token(settings: Settings) -> str:
    nonce = secrets.token_urlsafe(24)
    sig = hmac.new(
        settings.CSRF_SECRET.encode("utf-8"),
        nonce.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]
    return f"{nonce}.{sig}"


def verify_csrf_token_pair(cookie_val: str | None, header_val: str | None) -> bool:
    if not cookie_val or not header_val:
        return False
    return hmac.compare_digest(cookie_val, header_val)


def should_use_secure_cookie(request: Request, settings: Settings) -> bool:
    """
    Cookies must be Secure when not on localhost.
    Respects COOKIE_SECURE=true or non-localhost hostnames / HTTPS forwarded proto.
    """
    if settings.COOKIE_SECURE:
        return True
    forwarded_host = request.headers.get("x-forwarded-host", "")
    host_header = (
        (forwarded_host or request.headers.get("host") or request.url.hostname or "")
        .split(":")[0]
        .lower()
    )
    return host_header not in {"", "localhost", "127.0.0.1", "testserver"}


def is_demo_account(email: str, *, is_sample_profile: bool = False) -> bool:
    return is_sample_profile or (email.strip().lower() in SEEDED_DEMO_EMAILS)
