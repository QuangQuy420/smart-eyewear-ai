"""Roles, permissions and the rules that protect them, against a real database."""
import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.errors import AppError, ErrorCode
from app.db.session import get_sessionmaker
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.services.user_role_service import UserRoleService
from tests.helpers import Account, error_code, register

ROLES = "/api/v1/roles"


@pytest.fixture
def permissions(client: TestClient, admin: Account) -> dict[str, str]:
    items = client.get("/api/v1/permissions", headers=admin.headers).json()["data"]
    return {item["code"]: item["id"] for item in items}


@pytest.fixture
def roles(client: TestClient, admin: Account) -> dict[str, str]:
    items = client.get(ROLES, headers=admin.headers).json()["data"]
    return {item["name"]: item["id"] for item in items}


def _create_role(client: TestClient, admin: Account, *permission_ids: str) -> dict:
    body = {"name": f"role-{uuid.uuid4().hex[:8]}", "permissionIds": list(permission_ids)}
    response = client.post(ROLES, json=body, headers=admin.headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _assign(client: TestClient, caller: Account, user: Account, role_id: str):
    return client.post(
        f"/api/v1/users/{user.id}/roles", json={"roleId": role_id}, headers=caller.headers
    )


def _remove(client: TestClient, caller: Account, user: Account, role_id: str):
    return client.delete(f"/api/v1/users/{user.id}/roles/{role_id}", headers=caller.headers)


def test_admin_endpoints_need_the_permission(client: TestClient, user: Account) -> None:
    for path in ("/api/v1/users", ROLES, "/api/v1/permissions"):
        response = client.get(path, headers=user.headers)
        assert response.status_code == 403
        assert error_code(response) == "FORBIDDEN"


def test_role_life_cycle(
    client: TestClient, admin: Account, user: Account, permissions: dict[str, str]
) -> None:
    role = _create_role(client, admin, permissions["product:manage"])
    url = f"{ROLES}/{role['id']}"

    duplicate = {"name": role["name"].upper(), "permissionIds": []}
    assert error_code(client.post(ROLES, json=duplicate, headers=admin.headers)) == (
        "ROLE_ALREADY_EXISTS"
    )
    unknown_permission = {"name": "other", "permissionIds": [str(uuid.uuid4())]}
    assert error_code(client.post(ROLES, json=unknown_permission, headers=admin.headers)) == (
        "PERMISSION_NOT_FOUND"
    )

    assigned = _assign(client, admin, user, role["id"])
    assert assigned.status_code == 201
    assert assigned.json()["data"]["roles"] == ["CUSTOMER", role["name"]]
    assert _assign(client, admin, user, role["id"]).status_code == 201
    me = client.get("/api/v1/users/me", headers=user.headers).json()["data"]
    assert me["permissions"] == ["product:manage"]

    assert error_code(client.delete(url, headers=admin.headers)) == "ROLE_IN_USE"
    assert _remove(client, admin, user, role["id"]).json()["data"]["roles"] == ["CUSTOMER"]
    assert error_code(_remove(client, admin, user, role["id"])) == "USER_ROLE_NOT_ASSIGNED"

    updated = client.put(
        url, json={"name": role["name"], "description": " ", "permissionIds": []},
        headers=admin.headers,
    ).json()["data"]
    assert updated == {**role, "description": None, "permissions": []}
    deleted = client.delete(url, headers=admin.headers)
    assert deleted.json() == {"success": True, "message": "Role deleted", "data": None}


def test_system_roles_are_protected(
    client: TestClient, admin: Account, roles: dict[str, str], permissions: dict[str, str]
) -> None:
    url = f"{ROLES}/{roles['ADMIN']}"
    everything = list(permissions.values())

    def update(name: str, permission_ids: list[str]) -> str:
        body = {"name": name, "permissionIds": permission_ids}
        return error_code(client.put(url, json=body, headers=admin.headers))

    assert update("admin", everything) == "SYSTEM_ROLE_PROTECTED"
    assert update("ADMIN", [permissions["role:manage"]]) == "ADMIN_ROLE_PERMISSIONS_REQUIRED"
    for name in ("ADMIN", "CUSTOMER"):
        response = client.delete(f"{ROLES}/{roles[name]}", headers=admin.headers)
        assert error_code(response) == "SYSTEM_ROLE_PROTECTED"


def test_caller_cannot_assign_more_than_they_have(
    client: TestClient,
    admin: Account,
    user: Account,
    roles: dict[str, str],
    permissions: dict[str, str],
) -> None:
    helpdesk = _create_role(client, admin, permissions["user:manage-roles"])
    _assign(client, admin, user, helpdesk["id"])

    assert error_code(_assign(client, user, user, roles["ADMIN"])) == (
        "ROLE_EXCEEDS_CALLER_PERMISSIONS"
    )
    assert _assign(client, user, register(client), helpdesk["id"]).status_code == 201


def test_role_manager_cannot_grant_more_than_they_have(
    client: TestClient, admin: Account, user: Account, permissions: dict[str, str]
) -> None:
    role = _create_role(
        client, admin, permissions["role:manage"], permissions["user:manage-roles"]
    )
    _assign(client, admin, user, role["id"])
    url = f"{ROLES}/{role['id']}"

    def body(*codes: str) -> dict:
        return {"name": role["name"], "permissionIds": [permissions[code] for code in codes]}

    escalated = client.put(
        url, json=body("role:manage", "user:manage-roles", "order:manage"), headers=user.headers
    )
    assert escalated.status_code == 403
    assert error_code(escalated) == "ROLE_EXCEEDS_CALLER_PERMISSIONS"
    created = client.post(
        ROLES, json={**body("order:manage"), "name": "sneaky"}, headers=user.headers
    )
    assert error_code(created) == "ROLE_EXCEEDS_CALLER_PERMISSIONS"
    me = client.get("/api/v1/users/me", headers=user.headers).json()["data"]
    assert me["permissions"] == ["role:manage", "user:manage-roles"]

    # A role that already has more than the caller can still be edited, just not extended.
    stronger = _create_role(client, admin, permissions["order:manage"])
    renamed = {"name": f"{stronger['name']}-2", "permissionIds": [permissions["order:manage"]]}
    response = client.put(f"{ROLES}/{stronger['id']}", json=renamed, headers=user.headers)
    assert response.status_code == 200


def test_admin_can_give_back_a_permission_that_nobody_has(
    client: TestClient, admin: Account, roles: dict[str, str], permissions: dict[str, str]
) -> None:
    def update(codes: set[str]) -> int:
        body = {"name": "ADMIN", "permissionIds": [permissions[code] for code in codes]}
        return client.put(
            f"{ROLES}/{roles['ADMIN']}", json=body, headers=admin.headers
        ).status_code

    assert update(set(permissions) - {"order:manage"}) == 200
    assert update(set(permissions)) == 200


def test_last_admin_cannot_be_removed(
    client: TestClient, admin: Account, roles: dict[str, str]
) -> None:
    response = _remove(client, admin, admin, roles["ADMIN"])
    assert response.status_code == 409
    assert error_code(response) == "LAST_ADMIN"


def test_parallel_removal_waits_and_then_sees_the_last_admin(
    client: TestClient, admin: Account, user: Account, roles: dict[str, str]
) -> None:
    role_id = uuid.UUID(roles["ADMIN"])
    _assign(client, admin, user, roles["ADMIN"])

    async def remove_both() -> tuple[bool, AppError | None]:
        async with get_sessionmaker()() as first, get_sessionmaker()() as second:
            async with first.begin():
                # The first removal has passed its checks but is not committed yet.
                await RoleRepository(first).get_for_update(role_id)
                await UserRepository(first).remove_role(uuid.UUID(user.id), role_id)
                other = asyncio.create_task(
                    UserRoleService(second).remove_role(uuid.UUID(admin.id), role_id)
                )
                done, _ = await asyncio.wait([other], timeout=0.5)
            await asyncio.wait([other])
            return bool(done), other.exception()

    finished_early, error = client.portal.call(remove_both)
    assert not finished_early
    assert isinstance(error, AppError) and error.code == ErrorCode.LAST_ADMIN


def test_users_are_paged_newest_first(client: TestClient, admin: Account) -> None:
    created = [register(client).id for _ in range(3)]

    def page(number: int) -> dict:
        return client.get(
            "/api/v1/users", params={"page": number, "limit": 2}, headers=admin.headers
        ).json()

    first, second = page(1), page(2)
    ids = [item["id"] for item in first["data"] + second["data"]]
    assert ids[:3] == created[::-1]
    total = first["meta"]["total"]
    assert first["meta"] == {
        "page": 1, "limit": 2, "total": total, "totalPages": (total + 1) // 2,
    }
