"""`/api/v1/users/*`: the caller's own account, and user administration."""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.core.i18n import t
from app.routers.dependencies import CurrentUserId, PageParams, require_permission
from app.schemas.common import ApiResponse, ok, paginated
from app.schemas.user import (
    AssignRoleRequest,
    ChangePasswordRequest,
    ProfileDto,
    UpdateProfileRequest,
    UserDto,
)
from app.services.user_role_service import UserRoleService, get_user_role_service
from app.services.user_service import UserService, get_user_service

router = APIRouter(prefix="/api/v1/users", tags=["users"])

UserAdminId = Annotated[uuid.UUID, Depends(require_permission("user:manage-roles"))]


@router.get("")
async def list_users(
    _: UserAdminId, page: PageParams, service: UserService = Depends(get_user_service)
) -> ApiResponse[list[UserDto]]:
    """All users, newest first. Needs `user:manage-roles`."""
    users, total = await service.list_users(page.offset, page.limit)
    return paginated(t("user.list"), users, total=total, page=page.page, limit=page.limit)


@router.get("/me")
async def get_profile(
    user_id: CurrentUserId, service: UserService = Depends(get_user_service)
) -> ApiResponse[ProfileDto]:
    """The caller's account, profile, roles and permissions."""
    return ok(t("user.profile"), await service.get_profile(user_id))


@router.put("/me")
async def update_profile(
    user_id: CurrentUserId,
    body: UpdateProfileRequest,
    service: UserService = Depends(get_user_service),
) -> ApiResponse[ProfileDto]:
    """Changes only the fields in the body. A blank phone, avatar URL or address is cleared."""
    return ok(t("user.updateProfile"), await service.update_profile(user_id, body))


@router.put("/change-password")
async def change_password(
    user_id: CurrentUserId,
    body: ChangePasswordRequest,
    service: UserService = Depends(get_user_service),
) -> ApiResponse[None]:
    """All older access tokens stop working, the caller's own too: they must log in again."""
    await service.change_password(user_id, body)
    return ok(t("user.changePassword"))


@router.post("/{userId}/roles", status_code=status.HTTP_201_CREATED)
async def assign_role(
    caller_id: UserAdminId,
    user_id: Annotated[uuid.UUID, Path(alias="userId")],
    body: AssignRoleRequest,
    service: UserRoleService = Depends(get_user_role_service),
) -> ApiResponse[UserDto]:
    """Needs `user:manage-roles` and every permission of the role itself."""
    return ok(t("user.assignRole"), await service.assign_role(caller_id, user_id, body.role_id))


@router.delete("/{userId}/roles/{roleId}")
async def remove_role(
    _: UserAdminId,
    user_id: Annotated[uuid.UUID, Path(alias="userId")],
    role_id: Annotated[uuid.UUID, Path(alias="roleId")],
    service: UserRoleService = Depends(get_user_role_service),
) -> ApiResponse[UserDto]:
    """Needs `user:manage-roles`. 409 for `ADMIN` on the last active administrator."""
    return ok(t("user.removeRole"), await service.remove_role(user_id, role_id))
