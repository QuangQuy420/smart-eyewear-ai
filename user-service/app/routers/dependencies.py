"""Dependencies shared by the routers: the caller, their permissions, paging."""
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Query
from pydantic import BeforeValidator

from app.core.errors import AppError, ErrorCode
from app.services.authorization_service import AuthorizationService, get_authorization_service

_DEFAULT_LIMIT = 20
_MAX_LIMIT = 100
# Keeps the SQL offset within a bigint.
_MAX_INT = 2**31 - 1


async def get_current_user_id(
    authorization: str | None = Header(default=None),
    service: AuthorizationService = Depends(get_authorization_service),
) -> uuid.UUID:
    return await service.authenticate(authorization)


CurrentUserId = Annotated[uuid.UUID, Depends(get_current_user_id)]


def require_permission(permission: str) -> Callable[..., Awaitable[uuid.UUID]]:
    """A dependency that returns the caller's id, or answers 403 without `permission`."""

    async def check(
        user_id: CurrentUserId,
        service: AuthorizationService = Depends(get_authorization_service),
    ) -> uuid.UUID:
        await service.require_permission(user_id, permission)
        return user_id

    return check


@dataclass(frozen=True)
class Page:
    page: int
    limit: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.limit


def _blank_as(default: int) -> BeforeValidator:
    """`?page=` means the same as no `page` at all."""
    return BeforeValidator(lambda value: default if value == "" else value)


def get_page(
    page: Annotated[int, _blank_as(1), Query(le=_MAX_INT, description="From 1")] = 1,
    limit: Annotated[
        int, _blank_as(_DEFAULT_LIMIT), Query(le=_MAX_INT, description=f"1 to {_MAX_LIMIT}")
    ] = _DEFAULT_LIMIT,
) -> Page:
    if page < 1 or not 1 <= limit <= _MAX_LIMIT:
        raise AppError(ErrorCode.VALIDATION_FAILED)
    return Page(page, limit)


PageParams = Annotated[Page, Depends(get_page)]
