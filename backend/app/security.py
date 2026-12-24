"""Password hashing and login tokens."""

import threading
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .config import Settings


ALGORITHM = "HS256"
MINIMUM_SECRET_LENGTH = 32

_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
# Hashing is deliberately expensive, so only a few run at the same time.
_hash_slots = threading.BoundedSemaphore(4)


class LoginNotConfigured(Exception):
    """The token secret has not been created yet."""


def hash_password(password: str) -> str:
    with _hash_slots:
        return _hasher.hash(password)


# Checked when a username does not exist, so that the response takes as
# long as it does for a real account.
_UNKNOWN_USER_HASH = hash_password("no account has this password")


def verify_password(password: str, stored_hash: str | None) -> bool:
    with _hash_slots:
        try:
            _hasher.verify(stored_hash or _UNKNOWN_USER_HASH, password)
        except (VerificationError, InvalidHashError):
            return False
    return stored_hash is not None


def _secret(settings: Settings) -> str:
    secret = settings.auth_secret.get_secret_value()
    if len(secret) < MINIMUM_SECRET_LENGTH:
        raise LoginNotConfigured
    return secret


def create_token(settings: Settings, user_id: str, version: int) -> str:
    """Create a token tied to the account's current version.

    Logging out, changing a password or deactivating an account raises
    the version, which makes every earlier token invalid.
    """
    expires = datetime.now(timezone.utc) + timedelta(
        minutes=settings.token_minutes
    )
    return jwt.encode(
        {"sub": user_id, "ver": version, "exp": expires},
        _secret(settings), algorithm=ALGORITHM,
    )


def read_token(settings: Settings, token: str) -> tuple[str, int] | None:
    """Return (user ID, version), or None if the token is not valid."""
    try:
        claims = jwt.decode(
            token, _secret(settings), algorithms=[ALGORITHM],
            options={"require": ["sub", "ver", "exp"]},
        )
    except jwt.InvalidTokenError:
        return None
    return claims["sub"], claims["ver"]
