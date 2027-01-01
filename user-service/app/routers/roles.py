"""`/api/v1/roles` and `/api/v1/permissions`. Every endpoint needs `role:manage`."""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.core.i18n import t
from app.routers.dependencies import PageParams, require_permission
from app.schemas.common import ApiResponse, ok, paginated
from app.schemas.role import PermissionDto, RoleDto, RoleRequest
from app.services.role_service import RoleService, get_role_service

_require_role_admin = require_permission("role:manage")

router = APIRouter(prefix="/api/v1", tags=["roles"], dependencies=[Depends(_require_role_admin)])

RoleAdminId = Annotated[uuid.UUID, Depends(_require_role_admin)]

RoleId = Annotated[uuid.UUID, Path(alias="roleId")]


@router.get("/roles")
async def list_roles(
    page: PageParams, service: RoleService = Depends(get_role_service)
) -> ApiResponse[list[RoleDto]]:
    """Roles with their permissions, by name."""
    roles, total = await service.list_roles(page.offset, page.limit)
    return paginated(t("role.list"), roles, total=total, page=page.page, limit=page.limit)


@router.post("/roles", status_code=status.HTTP_201_CREATED)
async def create_role(
    caller_id: RoleAdminId, body: RoleRequest, service: RoleService = Depends(get_role_service)
) -> ApiResponse[RoleDto]:
    """409 when the name is taken (case is ignored), 404 for an unknown permission id, 403 for a
    permission that the caller does not have (administrators may grant all)."""
    return ok(t("role.create"), await service.create_role(caller_id, body))


@router.put("/roles/{roleId}")
async def update_role(
    caller_id: RoleAdminId,
    role_id: RoleId,
    body: RoleRequest,
    service: RoleService = Depends(get_role_service),
) -> ApiResponse[RoleDto]:
    """Replaces name, description and permissions. `ADMIN` and `CUSTOMER` keep their name, and
    `ADMIN` keeps the permissions that role management needs. 403 when a permission is added that
    the caller does not have (administrators may grant all)."""
    return ok(t("role.update"), await service.update_role(caller_id, role_id, body))


@router.delete("/roles/{roleId}")
async def delete_role(
    role_id: RoleId, service: RoleService = Depends(get_role_service)
) -> ApiResponse[None]:
    """409 for `ADMIN`, `CUSTOMER` and every role that a user still has."""
    await service.delete_role(role_id)
    return ok(t("role.delete"))


@router.get("/permissions")
async def list_permissions(
    page: PageParams, service: RoleService = Depends(get_role_service)
) -> ApiResponse[list[PermissionDto]]:
    """All permissions, by code. They are created by migrations only."""
    permissions, total = await service.list_permissions(page.offset, page.limit)
    return paginated(
        t("permission.list"), permissions, total=total, page=page.page, limit=page.limit
    )
