"""Registration, login, profile and passwords against a real database."""
import logging
import re
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tests.helpers import PASSWORD, Account, error_code, execute, login, register

ME = "/api/v1/users/me"
CHANGE_PASSWORD = "/api/v1/users/change-password"
RESET_PASSWORD = "/api/v1/auth/reset-password"


def _forgot_password(client: TestClient, email: str, caplog: pytest.LogCaptureFixture) -> str:
    """Asks for a reset and returns the token, which is only ever written to the log."""
    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger="app"):
        response = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert response.status_code == 200
    match = re.search(r"Password reset token for user \S+: (\S+)", caplog.text)
    return match[1] if match else ""


def _age_token(client: TestClient, account: Account) -> None:
    """Moves the revocation time 5 s ahead, as if the token had been issued before the change."""
    execute(
        client,
        "UPDATE users SET tokens_valid_after = tokens_valid_after + interval '5 seconds' "
        "WHERE id = :id",
        id=uuid.UUID(account.id),
    )


def test_register_normalizes_and_returns_the_new_user(client: TestClient) -> None:
    name = f"User_{uuid.uuid4().hex[:8]}"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{name}@Example.com",
            "username": name,
            "password": PASSWORD,
            "fullName": "  Nguyễn   An ",
            "phone": "",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["message"] == "Account created"
    assert body["data"] == {
        "id": body["data"]["id"],
        "email": f"{name}@example.com".lower(),
        "username": name.lower(),
        "roles": ["CUSTOMER"],
        "status": "ACTIVE",
    }
    profile = client.get(ME, headers=login(client, name.upper())).json()["data"]
    assert profile["fullName"] == "Nguyễn An"
    assert profile["phone"] is None


def test_concurrent_registrations_create_one_account(client: TestClient) -> None:
    username = f"race_{uuid.uuid4().hex[:8]}"
    body = {
        "email": f"{username}@example.com",
        "username": username,
        "password": PASSWORD,
        "fullName": "Race",
    }
    with ThreadPoolExecutor(4) as pool:
        responses = list(
            pool.map(lambda _: client.post("/api/v1/auth/register", json=body), range(4))
        )
    assert sorted(response.status_code for response in responses) == [201, 409, 409, 409]


def test_duplicate_email_and_username_have_their_own_codes(
    client: TestClient, user: Account
) -> None:
    body = {
        "email": user.email,
        "username": f"{user.username}_2",
        "password": PASSWORD,
        "fullName": "Copy",
    }
    same_email = client.post("/api/v1/auth/register", json=body)
    same_username = client.post(
        "/api/v1/auth/register",
        json={**body, "email": "other@example.com", "username": user.username},
    )
    assert error_code(same_email) == "EMAIL_ALREADY_EXISTS"
    assert error_code(same_username) == "USERNAME_ALREADY_EXISTS"


def test_login_failures_look_the_same(client: TestClient, user: Account) -> None:
    locked = register(client)
    execute(client, "UPDATE users SET status = 'LOCKED' WHERE id = :id", id=uuid.UUID(locked.id))

    attempts = [
        {"identifier": "nobody", "password": PASSWORD},
        {"identifier": user.username, "password": "wrong"},
        {"identifier": locked.username, "password": PASSWORD},
    ]
    responses = [
        client.post("/api/v1/auth/login", json=body, headers={"Accept-Language": "vi"})
        for body in attempts
    ]
    assert {response.status_code for response in responses} == {401}
    assert {response.json()["message"] for response in responses} == {
        "Email, username hoặc mật khẩu không chính xác"
    }
    # A token from before the lock is refused as well.
    assert client.get(ME, headers=locked.headers).status_code == 401


def test_profile_update_changes_only_what_was_sent(client: TestClient, user: Account) -> None:
    first = {"phone": "0901234567", "address": "1 Le Loi", "dateOfBirth": "2000-02-03"}
    client.put(ME, json=first, headers=user.headers)
    response = client.put(
        ME, json={"fullName": "   ", "phone": "", "address": None}, headers=user.headers
    )
    data = response.json()["data"]
    assert data["fullName"] == "Test User"
    assert data["phone"] is None
    assert data["address"] == "1 Le Loi"
    assert data["dateOfBirth"] == "2000-02-03"


def test_change_password_revokes_older_tokens(client: TestClient, user: Account) -> None:
    def change(current: str, new: str):
        body = {"currentPassword": current, "newPassword": new}
        return client.put(CHANGE_PASSWORD, json=body, headers=user.headers)

    assert error_code(change("wrong", "NewPassw0rd")) == "CURRENT_PASSWORD_INCORRECT"
    assert error_code(change(PASSWORD, PASSWORD)) == "NEW_PASSWORD_SAME_AS_CURRENT"
    assert change(PASSWORD, "NewPassw0rd").status_code == 200
    # A login in the same second as the change works.
    assert client.get(ME, headers=login(client, user.username, "NewPassw0rd")).status_code == 200

    _age_token(client, user)
    assert error_code(client.get(ME, headers=user.headers)) == "INVALID_TOKEN"
    state = client.get(
        f"/internal/v1/users/{user.id}/permissions",
        headers={"X-Internal-Key": "test-internal-key"},
    ).json()["data"]
    assert state["permissions"] == []
    assert state["status"] == "ACTIVE"
    assert isinstance(state["tokensValidAfter"], int)


def test_reset_token_works_once_even_for_parallel_requests(
    client: TestClient, user: Account, caplog: pytest.LogCaptureFixture
) -> None:
    replaced = _forgot_password(client, user.email, caplog)
    token = _forgot_password(client, user.email.upper(), caplog)

    def reset(number: int, token: str = token):
        return client.post(RESET_PASSWORD, json={"token": token, "newPassword": f"Passw0rd_{number}"})

    assert error_code(reset(0, replaced)) == "RESET_TOKEN_INVALID"
    with ThreadPoolExecutor(3) as pool:
        responses = list(pool.map(reset, [1, 2, 3]))
    statuses = [response.status_code for response in responses]
    assert sorted(statuses) == [200, 400, 400]
    assert {error_code(r) for r in responses if r.status_code == 400} == {"RESET_TOKEN_USED"}

    winner = statuses.index(200) + 1
    login(client, user.username, f"Passw0rd_{winner}")
    _age_token(client, user)
    assert client.get(ME, headers=user.headers).status_code == 401


def test_rejected_password_does_not_use_up_the_reset_token(
    client: TestClient, user: Account, caplog: pytest.LogCaptureFixture
) -> None:
    token = _forgot_password(client, user.email, caplog)
    same = client.post(RESET_PASSWORD, json={"token": token, "newPassword": PASSWORD})
    assert error_code(same) == "NEW_PASSWORD_SAME_AS_CURRENT"

    execute(
        client,
        "UPDATE password_reset_tokens SET expires_at = expires_at - interval '16 minutes' "
        "WHERE user_id = :id",
        id=uuid.UUID(user.id),
    )
    expired = client.post(RESET_PASSWORD, json={"token": token, "newPassword": "Passw0rd2"})
    assert error_code(expired) == "RESET_TOKEN_EXPIRED"


def test_forgot_password_does_not_reveal_unknown_emails(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    assert _forgot_password(client, "nobody@example.com", caplog) == ""
