"""Password hashing (bcrypt), access tokens (JWT) and password reset tokens."""
import asyncio
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import bcrypt
import jwt

from app.core.config import Settings

_BCRYPT_ROUNDS = 10
_JWT_ALGORITHM = "HS256"


async def hash_password(password: str) -> str:
    """Runs in a worker thread: bcrypt needs tens of milliseconds of CPU. It reads at most 72 bytes;
    the 24-character limit in `app/schemas/rules.py` keeps every password within that."""
    salt = bcrypt.gensalt(_BCRYPT_ROUNDS)
    hashed = await asyncio.to_thread(bcrypt.hashpw, password.encode(), salt)
    return hashed.decode()


async def verify_password(password: str, password_hash: str) -> bool:
    return await asyncio.to_thread(bcrypt.checkpw, password.encode(), password_hash.encode())


class InvalidTokenError(Exception):
    """The access token is malformed, expired or not signed by us."""


@dataclass(frozen=True)
class AccessToken:
    user_id: uuid.UUID
    # Whole epoch seconds (`iat`).
    issued_at: int


def create_access_token(
    settings: Settings, *, user_id: uuid.UUID, username: str, email: str
) -> str:
    """api-gateway reads `sub`, `userId`, `email` and `iat`; keep them in step with its guards."""
    now = datetime.now(UTC)
    claims = {
        "sub": username,
        "userId": str(user_id),
        "email": email,
        "iat": now,
        "exp": now + settings.jwt_lifetime,
    }
    return jwt.encode(claims, settings.jwt_key, algorithm=_JWT_ALGORITHM)


def read_access_token(settings: Settings, token: str) -> AccessToken:
    try:
        claims = jwt.decode(
            token,
            settings.jwt_key,
            algorithms=[_JWT_ALGORITHM],
            # verify_iat would reject tokens "from the future" when the clock steps back.
            options={"require": ["exp", "iat"], "verify_iat": False},
        )
        return AccessToken(user_id=uuid.UUID(claims["userId"]), issued_at=int(claims["iat"]))
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError, AttributeError) as exc:
        raise InvalidTokenError from exc


def generate_reset_token() -> str:
    return secrets.token_urlsafe(32)


def hash_reset_token(token: str) -> str:
    """Only the hash is stored. The token is random, so a fast hash is enough."""
    return hashlib.sha256(token.encode()).hexdigest()
