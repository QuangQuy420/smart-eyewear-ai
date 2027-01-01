"""The address book and the paging rules, against a real database."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tests.helpers import Account, error_code, register

ADDRESSES = "/api/v1/addresses"


def _body(address: str, is_default: bool | None = False) -> dict:
    return {
        "receiverName": "Nguyen  Van A ",
        "receiverPhone": "0901234567",
        "address": address,
        "isDefault": is_default,
    }


def _create(client: TestClient, user: Account, address: str, is_default: bool = False) -> dict:
    response = client.post(ADDRESSES, json=_body(address, is_default), headers=user.headers)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _list(client: TestClient, user: Account) -> list[tuple[str, bool]]:
    items = client.get(ADDRESSES, headers=user.headers).json()["data"]
    return [(item["address"], item["isDefault"]) for item in items]


def test_there_is_always_one_default(client: TestClient, user: Account) -> None:
    first = _create(client, user, "A")
    assert first["isDefault"] is True
    assert first["receiverName"] == "Nguyen Van A"
    assert first["createdAt"]

    _create(client, user, "B")
    third = _create(client, user, "C", is_default=True)
    assert _list(client, user) == [("C", True), ("B", False), ("A", False)]

    # The default cannot be switched off, only moved.
    url = f"{ADDRESSES}/{third['id']}"
    updated = client.put(url, json=_body("C2", False), headers=user.headers).json()["data"]
    assert updated == {**third, "address": "C2"}

    client.put(f"{ADDRESSES}/{first['id']}", json=_body("A", True), headers=user.headers)
    assert _list(client, user) == [("A", True), ("C2", False), ("B", False)]

    client.delete(f"{ADDRESSES}/{first['id']}", headers=user.headers)
    assert _list(client, user) == [("C2", True), ("B", False)]


def test_parallel_requests_leave_one_default(client: TestClient, user: Account) -> None:
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda name: _create(client, user, name, True), "ABCD"))
    assert [is_default for _, is_default in _list(client, user)] == [True, False, False, False]


def test_address_of_another_user_is_not_found(client: TestClient, user: Account) -> None:
    url = f"{ADDRESSES}/{_create(client, register(client), 'A')['id']}"
    for response in (
        client.put(url, json=_body("B"), headers=user.headers),
        client.delete(url, headers=user.headers),
    ):
        assert response.status_code == 404
        assert error_code(response) == "ADDRESS_NOT_FOUND"


@pytest.mark.parametrize(
    ("query", "details"),
    [
        ("page=0", None),
        ("limit=0", None),
        ("limit=101", None),
        ("page=abc", {"page": "This value is not valid"}),
        ("page=99999999999", {"page": "This value is not valid"}),
    ],
)
def test_bad_paging_is_rejected(
    client: TestClient, user: Account, query: str, details: dict | None
) -> None:
    response = client.get(f"{ADDRESSES}?{query}", headers=user.headers)
    assert response.status_code == 400
    assert response.json()["error"] == {"code": "VALIDATION_FAILED", "details": details}


def test_empty_list_has_meta(client: TestClient, user: Account) -> None:
    assert client.get(f"{ADDRESSES}?page=", headers=user.headers).json() == {
        "success": True,
        "message": "Addresses loaded",
        "data": [],
        "meta": {"page": 1, "limit": 20, "total": 0, "totalPages": 0},
    }
