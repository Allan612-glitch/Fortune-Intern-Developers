from datetime import datetime, timedelta, timezone
import hmac
from threading import BoundedSemaphore
from functools import lru_cache
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

import jwt
from fastapi import HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from pwdlib import PasswordHash

from Backend.core.config import settings

password_hash = PasswordHash.recommended()
ONE_TIME_HASH_PREFIX = "hmac-sha256:"


def hash_one_time_secret(secret: str, purpose: str) -> str:
    digest = hmac.new(
        settings.jwt_secret.encode(),
        f"{purpose}\0{secret}".encode(),
        sha256,
    ).hexdigest()
    return f"{ONE_TIME_HASH_PREFIX}{digest}"


def verify_one_time_secret(secret: str, stored_hash: str, purpose: str) -> bool:
    if stored_hash.startswith(ONE_TIME_HASH_PREFIX):
        return hmac.compare_digest(hash_one_time_secret(secret, purpose), stored_hash)
    return verify_password(secret, stored_hash)


PASSWORD_CHECK_WAIT_SECONDS = 20
_password_slots = BoundedSemaphore(max(1, settings.password_check_concurrency))


def _run_password_work(work, *args):
    if not _password_slots.acquire(timeout=PASSWORD_CHECK_WAIT_SECONDS):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Many people are signing in right now. Please try again in a few seconds.",
            headers={"Retry-After": "5"},
        )
    try:
        return work(*args)
    finally:
        _password_slots.release()


@lru_cache(maxsize=1)
def unknown_account_hash() -> str:
    """A real hash that no password matches, checked when an email has no account."""
    return password_hash.hash(token_urlsafe(32))


def hash_password(password: str) -> str:
    return _run_password_work(password_hash.hash, password)


def verify_password(password: str, password_hash_value: str) -> bool:
    return _run_password_work(password_hash.verify, password, password_hash_value)


def create_access_token(user_id: UUID, token_version: int = 0) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "type": "access",
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


STAFF_SESSION_SECONDS = 15 * 60


def create_staff_session(user_id: UUID, token_version: int, *, two_factor: bool = False) -> str:
    return jwt.encode(
        {"sub": str(user_id), "ver": token_version, "type": "staff", "two_factor": two_factor,
         "exp": datetime.now(timezone.utc) + timedelta(seconds=STAFF_SESSION_SECONDS)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def verify_staff_session(token: str, user_id: UUID, token_version: int, *, need_two_factor: bool) -> bool:
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm],
                            options={"require": ["exp", "sub", "ver", "type"]})
    except jwt.InvalidTokenError:
        return False
    if need_two_factor and claims.get("two_factor") is not True:
        return False
    return claims["type"] == "staff" and claims["sub"] == str(user_id) and claims["ver"] == token_version


TWO_FACTOR_CHALLENGE_SECONDS = 10 * 60


def _email_code_hash(user_id: UUID, code: str) -> str:
    return hash_one_time_secret(code, f"two-factor-email\0{user_id}")


def create_two_factor_challenge(user_id: UUID, token_version: int, stage: str, email_code: str = "") -> str:
    """Proof that the earlier sign-in steps passed. stage is "email", "setup" or "verify"."""
    return jwt.encode(
        {"sub": str(user_id), "ver": token_version, "type": f"two-factor-{stage}",
         "code": _email_code_hash(user_id, email_code) if stage == "email" else None,
         "exp": datetime.now(timezone.utc) + timedelta(seconds=TWO_FACTOR_CHALLENGE_SECONDS)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def two_factor_challenge_stage(token: str, user_id: UUID, token_version: int) -> str | None:
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm],
                            options={"require": ["exp", "sub", "ver", "type"]})
    except jwt.InvalidTokenError:
        return None
    if claims["sub"] != str(user_id) or claims["ver"] != token_version:
        return None
    return {"two-factor-email": "email", "two-factor-setup": "setup",
            "two-factor-verify": "verify"}.get(claims["type"])


def email_code_matches(challenge: str, user_id: UUID, code: str) -> bool:
    """Call only after two_factor_challenge_stage accepted this challenge as "email"."""
    claims = jwt.decode(challenge, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    return hmac.compare_digest(claims["code"], _email_code_hash(user_id, code))


def create_refresh_token(
    user_id: UUID,
    token_version: int = 0,
    remember_me: bool = False,
) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.refresh_token_expire_days
    )
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "type": "refresh",
        "remember_me": remember_me,
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def get_user_id_from_refresh_token(token: str) -> tuple[UUID, int, bool]:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        token_version = payload.get("ver", 0)
        if payload.get("type") != "refresh":
            raise ValueError("Invalid refresh token type")
        if not isinstance(token_version, int) or token_version < 0:
            raise ValueError("Invalid token version")
        remember_me = payload.get("remember_me", False)
        if not isinstance(remember_me, bool):
            raise ValueError("Invalid remember-me claim")
        return UUID(payload["sub"]), token_version, remember_me
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        ) from None


def _trusted_device_claim(email: str, client_fingerprint: str) -> str:
    return hmac.new(
        settings.jwt_secret.encode(),
        f"trusted-device\0{email.strip().lower()}\0{client_fingerprint}".encode(),
        sha256,
    ).hexdigest()


def create_trusted_device_token(email: str, client_fingerprint: str) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    payload = {
        "purpose": "trusted-device",
        "sub": _trusted_device_claim(email, client_fingerprint),
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def verify_trusted_device_token(
    token: str | None,
    email: str,
    client_fingerprint: str,
) -> bool:
    if not token:
        return False

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.InvalidTokenError:
        return False
    expected_claim = _trusted_device_claim(email, client_fingerprint)
    token_claim = payload.get("sub")
    return (
        payload.get("purpose") == "trusted-device"
        and isinstance(token_claim, str)
        and hmac.compare_digest(token_claim, expected_claim)
    )


def get_user_id_from_token(
    credentials: HTTPAuthorizationCredentials | None,
) -> tuple[UUID, int]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        token_version = payload.get("ver", 0)
        if payload.get("type") not in (None, "access"):
            raise ValueError("Invalid access token type")
        if not isinstance(token_version, int) or token_version < 0:
            raise ValueError("Invalid token version")
        return UUID(payload["sub"]), token_version
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
