"""`/internal/*`: service-to-service endpoints, protected by `X-Internal-Key`."""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.core.i18n import t
from app.core.internal_auth import require_internal_key
from app.schemas.common import ApiResponse, ok
from app.schemas.user import AuthorizationStateDto
from app.services.authorization_service import AuthorizationService, get_authorization_service

router = APIRouter(
    prefix="/internal/v1", tags=["internal"], dependencies=[Depends(require_internal_key)]
)


@router.get("/users/{userId}/permissions")
async def get_user_permissions(
    user_id: Annotated[uuid.UUID, Path(alias="userId")],
    service: AuthorizationService = Depends(get_authorization_service),
) -> ApiResponse[AuthorizationStateDto]:
    """Permissions, status and token cut-off of a user, for the permission cache of api-gateway."""
    return ok(t("user.permissions"), await service.get_state(user_id))
