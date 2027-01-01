import uuid

from app.schemas.common import RequestModel, ResponseModel
from app.schemas.rules import Description, RoleName


class RoleRequest(RequestModel):
    """Body of both create and update; an update replaces all three values."""

    name: RoleName
    description: Description | None = None
    permission_ids: set[uuid.UUID]


class PermissionDto(ResponseModel):
    id: uuid.UUID
    code: str
    description: str | None


class RoleDto(ResponseModel):
    id: uuid.UUID
    name: str
    description: str | None
    permissions: list[PermissionDto]
