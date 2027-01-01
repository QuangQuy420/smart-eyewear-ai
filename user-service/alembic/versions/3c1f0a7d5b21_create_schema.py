"""create schema

Revision ID: 3c1f0a7d5b21
Revises:
Create Date: 2027-01-01 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "3c1f0a7d5b21"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _entity_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    ]


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "users",
        *_entity_columns(),
        sa.Column("email", sa.String(100), nullable=False),
        sa.Column("username", sa.String(50), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("tokens_valid_after", sa.DateTime()),
        sa.UniqueConstraint("email", name="uk_users_email"),
        sa.UniqueConstraint("username", name="uk_users_username"),
    )
    op.create_index("idx_users_email", "users", ["email"])
    op.create_index("idx_users_username", "users", ["username"])

    op.create_table(
        "profiles",
        *_entity_columns(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(100), nullable=False),
        sa.Column("phone", sa.String(20)),
        sa.Column("avatar_url", sa.String(500)),
        sa.Column("address", sa.String(255)),
        sa.Column("date_of_birth", sa.Date()),
        sa.UniqueConstraint("user_id", name="uk_profiles_user_id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_profiles_user_id"),
    )

    op.create_table(
        "password_reset_tokens",
        *_entity_columns(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime()),
        sa.UniqueConstraint("token_hash", name="uk_password_reset_tokens_token_hash"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_password_reset_tokens_user_id"
        ),
    )
    op.create_index("idx_password_reset_token_hash", "password_reset_tokens", ["token_hash"])
    op.create_index("idx_password_reset_user_id", "password_reset_tokens", ["user_id"])

    op.create_table(
        "addresses",
        *_entity_columns(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("receiver_name", sa.String(100), nullable=False),
        sa.Column("receiver_phone", sa.String(20), nullable=False),
        sa.Column("address", sa.String(255), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_addresses_user_id"),
    )
    op.create_index("idx_addresses_user_id", "addresses", ["user_id"])

    op.create_table(
        "permissions",
        *_entity_columns(),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("description", sa.String(255)),
        sa.UniqueConstraint("code", name="uk_permissions_code"),
    )
    op.create_table(
        "roles",
        *_entity_columns(),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("description", sa.String(255)),
        sa.UniqueConstraint("name", name="uk_roles_name"),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), primary_key=True),
        sa.Column("permission_id", sa.Uuid(), primary_key=True),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name="fk_role_permissions_role_id"),
        sa.ForeignKeyConstraint(
            ["permission_id"], ["permissions.id"], name="fk_role_permissions_permission_id"
        ),
    )
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("role_id", sa.Uuid(), primary_key=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_roles_user_id"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name="fk_user_roles_role_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    for table in (
        "user_roles",
        "role_permissions",
        "roles",
        "permissions",
        "addresses",
        "password_reset_tokens",
        "profiles",
        "users",
    ):
        op.drop_table(table)
