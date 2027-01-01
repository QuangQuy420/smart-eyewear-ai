"""Envelope, validation and language of the responses. No database is used."""
import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from starlette.types import Receive, Scope, Send

from app.core.unexpected_errors import UnexpectedErrorMiddleware
from app.main import app

VI = {"Accept-Language": "vi-VN,vi;q=0.9"}
REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
RESET = "/api/v1/auth/reset-password"


@pytest.fixture(scope="module")
def http() -> TestClient:
    return TestClient(app)


def test_health(http: TestClient) -> None:
    response = http.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("headers", "message", "detail"),
    [
        ({}, "The input is not valid", "Enter a new password"),
        (VI, "Dữ liệu đầu vào không hợp lệ", "Mật khẩu mới không được để trống"),
    ],
)
def test_validation_error_envelope_in_both_languages(
    http: TestClient, headers: dict[str, str], message: str, detail: str
) -> None:
    response = http.post(RESET, json={"token": "x", "newPassword": None}, headers=headers)
    assert response.status_code == 400
    assert response.json() == {
        "success": False,
        "message": message,
        "data": None,
        "error": {"code": "VALIDATION_FAILED", "details": {"newPassword": detail}},
    }


def test_every_invalid_field_is_reported(http: TestClient) -> None:
    body = {
        "email": "a@x..com",
        "username": "no spaces",
        "password": "onlyletters",
        "fullName": "R2-D2",
        "phone": "123",
    }
    details = http.post(REGISTER, json=body).json()["error"]["details"]
    assert details == {
        "email": "The email format is not valid",
        "username": "The username can only contain letters, numbers and underscores",
        "password": "The password must have at least one letter and one number",
        "fullName": "The full name contains characters that are not allowed",
        "phone": "The phone number must have 10 digits and start with 0",
    }


def test_password_stays_within_the_72_bytes_of_bcrypt(http: TestClient) -> None:
    # 14 characters for Python, but 26 UTF-16 units. Four-byte characters count twice.
    response = http.post(RESET, json={"token": "x", "newPassword": "😀" * 12 + "a1"})
    assert response.json()["error"]["details"] == {
        "newPassword": "The new password must have 8 to 24 characters"
    }


@pytest.mark.parametrize(
    "content", [b"", b"{", b"[]", b'{"identifier": {}, "password": "x"}', b"\xff"]
)
def test_unreadable_body_is_a_bad_request(http: TestClient, content: bytes) -> None:
    response = http.post(LOGIN, content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert response.json()["error"] == {"code": "BAD_REQUEST", "details": None}


def test_unknown_route_and_wrong_method(http: TestClient) -> None:
    assert http.get("/api/v1/nothing").json()["error"]["code"] == "NOT_FOUND"
    response = http.get(LOGIN)
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


@pytest.mark.parametrize("headers", [{}, {"X-Internal-Key": "wrong"}])
def test_internal_endpoint_needs_the_key(http: TestClient, headers: dict[str, str]) -> None:
    # The user id is invalid too: the key is checked first.
    response = http.get("/internal/v1/users/x/permissions", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "INVALID_INTERNAL_KEY"


@pytest.mark.parametrize("authorization", [None, "Bearer x", "bearer x", "Basic x"])
def test_missing_or_bad_token_is_401(http: TestClient, authorization: str | None) -> None:
    headers = {"Authorization": authorization} if authorization else {}
    response = http.get("/api/v1/users/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


def test_request_id_is_kept_or_replaced(http: TestClient) -> None:
    kept = http.get("/health", headers={"X-Request-Id": "abcd-1234"})
    replaced = http.get("/health", headers={"X-Request-Id": "not valid!"})
    assert kept.headers["X-Request-Id"] == "abcd-1234"
    assert len(replaced.headers["X-Request-Id"]) == 36


def test_an_unexpected_error_is_answered_without_raising_it_again() -> None:
    """A raised error would make uvicorn close the connection of the gateway."""

    async def broken_app(scope: Scope, receive: Receive, send: Send) -> None:
        raise RuntimeError("boom")

    app = UnexpectedErrorMiddleware(broken_app, lambda: JSONResponse({}, status_code=500))

    # TestClient raises an error that leaves the app.
    assert TestClient(app).get("/").status_code == 500
