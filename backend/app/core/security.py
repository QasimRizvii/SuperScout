"""
SuperScout Backend — Core Security Utilities

Provides:
- Argon2id password hashing & verification
- Password complexity & normalized email validation
- Short-lived HS256 JWT creation & verification
- CSPRNG opaque token generation & SHA-256 hashing
- Safe reverse-proxy client IP resolution
"""
from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets
from typing import Any, Dict, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Request
import jwt
from jwt import InvalidTokenError

from app.core.config import get_settings

# Explicit Argon2id configuration (OWASP-recommended parameters)
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MiB
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

# Pre-computed dummy Argon2id hash to mitigate email-enumeration timing side channels
_DUMMY_HASH = _password_hasher.hash("SuperScout_Timing_Padding_2026!#")

_EMAIL_REGEX = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+$")


def normalize_email(email: str) -> str:
    """Normalize and validate an email address."""
    cleaned = (email or "").strip().lower()
    if len(cleaned) > 255 or not _EMAIL_REGEX.match(cleaned):
        raise ValueError("Please provide a valid email address.")
    return cleaned


def validate_password_strength(password: str) -> str:
    """
    Enforce baseline password length & complexity rules without logging secrets.
    Requirements: 10-128 chars, uppercase, lowercase, digit, and special character.
    """
    if not isinstance(password, str):
        raise ValueError("Password must be a string.")
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must include at least one digit.")
    if not re.search(r"[^A-Za-z0-9\s]", password):
        raise ValueError("Password must include at least one special character.")
    return password


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash cleanly."""
    try:
        return bool(_password_hasher.verify(password_hash, plain_password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def dummy_verify_password(plain_password: str) -> None:
    """Perform a constant-work dummy verify when an email does not exist."""
    try:
        _password_hasher.verify(_DUMMY_HASH, plain_password or "invalid")
    except Exception:
        pass


def needs_password_rehash(password_hash: str) -> bool:
    """Check whether stored Argon2id parameters should be upgraded."""
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except Exception:
        return False


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token_sha256(token: str) -> str:
    """Return hex SHA-256 digest of a bearer/refresh/CSRF secret."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: int,
    role: str,
    token_version: int,
    session_uid: Optional[str] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a short-lived signed JWT access token."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: Dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "tv": token_version,
        "sid": session_uid,
        "jti": secrets.token_hex(12),
        "iss": "superscout",
        "aud": "superscout-api",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and strictly verify signature, expiration, issuer, and audience."""
    settings = get_settings()
    return jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=["HS256"],
        audience="superscout-api",
        issuer="superscout",
        options={"require": ["sub", "role", "tv", "exp", "iat"]},
    )


def safe_decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Return decoded claims or None on any JWT validation failure."""
    try:
        return decode_access_token(token)
    except InvalidTokenError:
        return None


def get_client_ip(request: Request) -> str:
    """
    Resolve client IP safely from socket peer or configured reverse proxy hops.
    Never blindly trust the leftmost client-spoofable X-Forwarded-For entry.
    """
    settings = get_settings()
    trusted_hops = max(0, int(settings.TRUSTED_PROXY_COUNT))
    if trusted_hops > 0:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            if parts:
                idx = max(0, len(parts) - trusted_hops)
                return parts[idx][:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"

