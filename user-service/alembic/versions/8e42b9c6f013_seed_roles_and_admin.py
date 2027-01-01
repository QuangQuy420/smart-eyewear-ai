"""seed roles, permissions and the local admin account

Revision ID: 8e42b9c6f013
Revises: 3c1f0a7d5b21
Create Date: 2027-01-01 09:05:00

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8e42b9c6f013"
down_revision: Union[str, Sequence[str], None] = "3c1f0a7d5b21"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        """
        INSERT INTO permissions (id, created_at, updated_at, code, description)
        SELECT gen_random_uuid(), now(), now(), code, description
        FROM (VALUES
            ('product:manage', 'Create, edit and delete products and product images'),
            ('role:manage', 'Create, edit and delete roles and set their permissions'),
            ('user:manage-roles', 'Assign roles to users and remove them'),
            ('order:manage', 'View all customer orders and update their status'),
            ('saga-settings:manage', 'View and edit the retry settings of the checkout saga'),
            ('catalog:manage', 'Create, edit and delete brands and product categories')
        ) AS seed (code, description)
        """
    )
    op.execute(
        """
        INSERT INTO roles (id, created_at, updated_at, name, description) VALUES
            (gen_random_uuid(), now(), now(), 'CUSTOMER', 'Customer'),
            (gen_random_uuid(), now(), now(), 'ADMIN', 'Administrator')
        """
    )
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p WHERE r.name = 'ADMIN'
        """
    )
    # For local use: log in as "admin" with the password "Admin@123".
    op.execute(
        """
        INSERT INTO users (id, created_at, updated_at, email, username, password_hash, status)
        VALUES (gen_random_uuid(), now(), now(), 'admin@example.com', 'admin',
                '$2b$12$1UjHn8ti8Y.Wqi//fNBQ4uGmrgAN0p9RE.C8nMzTPjO2c0y6sRXGO', 'ACTIVE')
        """
    )
    op.execute(
        """
        INSERT INTO profiles (id, created_at, updated_at, user_id, full_name)
        SELECT gen_random_uuid(), now(), now(), id, 'Administrator'
        FROM users WHERE username = 'admin'
        """
    )
    op.execute(
        """
        INSERT INTO user_roles (user_id, role_id)
        SELECT u.id, r.id FROM users u CROSS JOIN roles r
        WHERE u.username = 'admin' AND r.name = 'ADMIN'
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "TRUNCATE user_roles, role_permissions, password_reset_tokens, addresses, profiles, "
        "users, roles, permissions"
    )
