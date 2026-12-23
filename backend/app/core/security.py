import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGORITHM = "HS256"


def normalize_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if digits.startswith("998") and len(digits) == 12:
        return f"+{digits}"
    if len(digits) == 9:
        return f"+998{digits}"
    raise ValueError("Enter a valid Uzbekistan phone number.")


USERNAME_PATTERN = re.compile(r"^[a-z][a-z0-9._]{2,31}$")


def normalize_username(value: str) -> str | None:
    """Lower-cased username if it is well-formed (3-32 chars, starts with a
    letter, then letters/digits/dot/underscore), else None."""
    candidate = (value or "").strip().lower().lstrip("@")
    return candidate if USERNAME_PATTERN.match(candidate) else None


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def set_password(user, password: str) -> None:
    """Store a new password and revoke every session opened with the old one.
    The version is raised in SQL, so refresh the user before reading it."""
    user.password_hash = hash_password(password)
    user.token_version = type(user).token_version + 1


def token_is_current(payload: dict[str, Any], user) -> bool:
    """False once the password changed after this token was issued. Tokens
    from before versions existed carry none and count as version 0."""
    return payload.get("ver", 0) == user.token_version


def create_token(
    subject: str, token_type: str, expires_delta: timedelta, *,
    session_until: int | None = None, version: int = 0,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
        "jti": secrets.token_urlsafe(16),
        "ver": version,
    }
    if session_until is not None:
        payload["session_until"] = session_until
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise ValueError("Invalid or expired session.") from exc
    if payload.get("type") != expected_type:
        raise ValueError("Invalid token type.")
    return payload


def hash_value(value: str) -> str:
    """Deterministic keyed hash used for OTP codes and rate-limit/cooldown keys."""
    return hashlib.sha256(f"{value}:{settings.csrf_secret}".encode()).hexdigest()


def hash_otp(code: str) -> str:
    return hash_value(code)


def new_otp() -> str:
    return f"{secrets.randbelow(100000):05d}"
