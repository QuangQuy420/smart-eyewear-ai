import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    hash_password,
    read_access_token,
    verify_password,
)
from app.db.models import UserStatus
from app.repositories.user_repository import AccountState
from app.services.authorization_service import accepts_token

USER_ID = uuid.uuid4()


def _token(**changes: object) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    claims = {"userId": str(USER_ID), "iat": now, "exp": now + timedelta(hours=1), **changes}
    return jwt.encode(
        {name: value for name, value in claims.items() if value is not None},
        settings.jwt_key,
        algorithm="HS256",
    )


def test_access_token_has_the_claims_the_gateway_reads() -> None:
    settings = get_settings()
    token = create_access_token(settings, user_id=USER_ID, username="alice", email="a@example.com")

    claims = jwt.decode(token, settings.jwt_key, algorithms=["HS256"])
    assert claims["sub"] == "alice"
    assert claims["userId"] == str(USER_ID)
    assert claims["email"] == "a@example.com"
    assert claims["exp"] - claims["iat"] == 3600
    assert read_access_token(settings, token).user_id == USER_ID


@pytest.mark.parametrize(
    "token",
    [
        "not-a-token",
        _token(exp=datetime.now(UTC) - timedelta(seconds=1)),
        _token(userId=None),
        _token(userId="not-a-uuid"),
        jwt.encode({"userId": str(USER_ID), "iat": 1, "exp": 9999999999}, "k" * 32, "HS256"),
        jwt.encode({"userId": str(USER_ID), "iat": 1, "exp": 9999999999}, None, "none"),
    ],
    ids=["garbage", "expired", "no user id", "bad user id", "other key", "unsigned"],
)
def test_bad_access_tokens_are_rejected(token: str) -> None:
    with pytest.raises(InvalidTokenError):
        read_access_token(get_settings(), token)


def test_tokens_from_before_the_cut_off_are_revoked() -> None:
    cut_off = datetime(2026, 1, 1, 0, 0, 10)
    cut_off_epoch = int(cut_off.replace(tzinfo=UTC).timestamp())
    account = AccountState(UserStatus.ACTIVE, cut_off)

    assert not accepts_token(account, cut_off_epoch - 1)
    assert accepts_token(account, cut_off_epoch)
    assert accepts_token(AccountState(UserStatus.ACTIVE, None), 0)
    assert not accepts_token(AccountState(UserStatus.LOCKED, None), cut_off_epoch)


def test_existing_bcrypt_hashes_still_work() -> None:
    seeded_admin = "$2b$12$1UjHn8ti8Y.Wqi//fNBQ4uGmrgAN0p9RE.C8nMzTPjO2c0y6sRXGO"
    older_prefix = asyncio.run(hash_password("Passw0rd1")).replace("$2b$", "$2a$", 1)

    assert asyncio.run(verify_password("Admin@123", seeded_admin))
    assert not asyncio.run(verify_password("Admin@124", seeded_admin))
    assert asyncio.run(verify_password("Passw0rd1", older_prefix))
