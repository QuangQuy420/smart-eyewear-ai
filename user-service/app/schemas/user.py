import uuid
from datetime import date
from typing import Self

from app.db.models import User, UserStatus
from app.schemas.common import RequestModel, ResponseModel
from app.schemas.rules import (
    AvatarUrl,
    BirthDate,
    ExistingPassword,
    FullNameUpdate,
    NewPassword,
    OptionalAddress,
    OptionalPhone,
)


class UpdateProfileRequest(RequestModel):
    """A missing or null field stays as it is; a blank phone, avatar URL or address is cleared."""

    full_name: FullNameUpdate | None = None
    phone: OptionalPhone | None = None
    avatar_url: AvatarUrl | None = None
    address: OptionalAddress | None = None
    date_of_birth: BirthDate = None


class ChangePasswordRequest(RequestModel):
    current_password: ExistingPassword
    new_password: NewPassword


class AssignRoleRequest(RequestModel):
    role_id: uuid.UUID


class UserDto(ResponseModel):
    id: uuid.UUID
    email: str
    username: str
    roles: list[str]
    status: UserStatus

    @classmethod
    def from_user(cls, user: User) -> Self:
        return cls(
            id=user.id,
            email=user.email,
            username=user.username,
            roles=[role.name for role in user.roles],
            status=user.status,
        )


class ProfileDto(ResponseModel):
    user_id: uuid.UUID
    email: str
    username: str
    roles: list[str]
    permissions: list[str]
    status: UserStatus
    full_name: str
    phone: str | None
    avatar_url: str | None
    address: str | None
    date_of_birth: date | None


class AuthorizationStateDto(ResponseModel):
    """What api-gateway caches per user. It rejects a token issued before `tokensValidAfter` (epoch
    seconds, null = nothing revoked) and every token of a user who is not `ACTIVE`."""

    permissions: list[str]
    status: UserStatus
    tokens_valid_after: int | None
