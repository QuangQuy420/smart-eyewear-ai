"""ORM models of `auth_db`.

Timestamps are `timestamp without time zone` and always hold UTC.
"""
import uuid
from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    Enum,
    ForeignKey,
    Index,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class UserStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    LOCKED = "LOCKED"


role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", Uuid, ForeignKey("roles.id", name="fk_role_permissions_role_id"), primary_key=True),
    Column(
        "permission_id",
        Uuid,
        ForeignKey("permissions.id", name="fk_role_permissions_permission_id"),
        primary_key=True,
    ),
)

user_roles = Table(
    "user_roles",
    Base.metadata,
    Column("user_id", Uuid, ForeignKey("users.id", name="fk_user_roles_user_id"), primary_key=True),
    Column("role_id", Uuid, ForeignKey("roles.id", name="fk_user_roles_role_id"), primary_key=True),
)


class EntityMixin:
    """Columns that every entity table has."""

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)


class Permission(EntityMixin, Base):
    __tablename__ = "permissions"
    __table_args__ = (UniqueConstraint("code", name="uk_permissions_code"),)

    code: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(255))


class Role(EntityMixin, Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("name", name="uk_roles_name"),)

    name: Mapped[str] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(String(255))

    permissions: Mapped[list[Permission]] = relationship(
        secondary=role_permissions, order_by=Permission.code
    )


class User(EntityMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uk_users_email"),
        UniqueConstraint("username", name="uk_users_username"),
        Index("idx_users_email", "email"),
        Index("idx_users_username", "username"),
    )

    # Both are stored in lower case, so lookups can compare them directly.
    email: Mapped[str] = mapped_column(String(100))
    username: Mapped[str] = mapped_column(String(50))
    password_hash: Mapped[str] = mapped_column(String(255))
    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus, native_enum=False, length=20), default=UserStatus.ACTIVE
    )
    # Access tokens issued before this time are revoked. Whole seconds, like the JWT `iat`.
    tokens_valid_after: Mapped[datetime | None]

    roles: Mapped[list[Role]] = relationship(secondary=user_roles, order_by=Role.name)
    profile: Mapped["Profile | None"] = relationship(back_populates="user")


class Profile(EntityMixin, Base):
    __tablename__ = "profiles"
    __table_args__ = (UniqueConstraint("user_id", name="uk_profiles_user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", name="fk_profiles_user_id"))
    full_name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(20))
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    address: Mapped[str | None] = mapped_column(String(255))
    date_of_birth: Mapped[date | None] = mapped_column(Date)

    user: Mapped[User] = relationship(back_populates="profile")


class PasswordResetToken(EntityMixin, Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uk_password_reset_tokens_token_hash"),
        Index("idx_password_reset_token_hash", "token_hash"),
        Index("idx_password_reset_user_id", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", name="fk_password_reset_tokens_user_id")
    )
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]

    user: Mapped[User] = relationship()


class Address(EntityMixin, Base):
    __tablename__ = "addresses"
    __table_args__ = (Index("idx_addresses_user_id", "user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", name="fk_addresses_user_id"))
    receiver_name: Mapped[str] = mapped_column(String(100))
    receiver_phone: Mapped[str] = mapped_column(String(20))
    address: Mapped[str] = mapped_column(String(255))
    is_default: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
