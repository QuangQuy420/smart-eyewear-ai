"""create order tables

Revision ID: 0001
Revises:

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ORDER_STATUS_CHECK = (
    "status IN ('PENDING', 'AWAITING_PAYMENT', 'CONFIRMED', 'PROCESSING', 'SHIPPING', "
    "'DELIVERED', 'COMPLETED', 'CANCELLED')"
)


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("order_code", sa.String(50), nullable=False, unique=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("total_amount", sa.Numeric(19, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("payment_id", sa.Uuid()),
        sa.Column("payment_method", sa.String(30)),
        sa.Column("payment_status", sa.String(30), nullable=False, server_default="UNPAID"),
        sa.Column("receiver_name", sa.String(150), nullable=False),
        sa.Column("receiver_phone", sa.String(20), nullable=False),
        sa.Column("shipping_address", sa.String(500), nullable=False),
        sa.Column("note", sa.String(1000)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("transaction_code", sa.String(100)),
        sa.Column(
            "reconciliation_attempts", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column("last_reconciliation_attempt_at", sa.DateTime()),
        sa.Column(
            "reconciliation_exhausted", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("stock_release_pending", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("version", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("payment_deadline", sa.DateTime()),
        sa.CheckConstraint("total_amount >= 0", name="chk_orders_total_amount"),
        sa.CheckConstraint(
            "payment_status IN ('UNPAID', 'PENDING', 'PAID', 'FAILED', 'CANCELLED', 'REFUNDED')",
            name="chk_orders_payment_status",
        ),
        sa.CheckConstraint(_ORDER_STATUS_CHECK, name="chk_orders_status"),
    )
    op.create_index("idx_orders_user_id", "orders", ["user_id"])
    op.create_index("idx_orders_status", "orders", ["status"])
    op.create_index("idx_orders_created_at", "orders", ["created_at"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("product_name", sa.String(255), nullable=False),
        sa.Column("product_image_url", sa.String(1000)),
        sa.Column("unit_price", sa.Numeric(19, 2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("subtotal", sa.Numeric(19, 2), nullable=False),
        sa.Column("variant_id", sa.Uuid(), nullable=False),
        sa.Column("sku_variant", sa.String(100)),
        sa.Column("color", sa.String(100)),
        sa.Column("size", sa.String(100)),
        sa.Column("color_hex", sa.String(7)),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name="fk_order_items_order", ondelete="CASCADE"
        ),
        sa.CheckConstraint("unit_price >= 0", name="chk_order_items_unit_price"),
        sa.CheckConstraint("quantity > 0", name="chk_order_items_quantity"),
        sa.CheckConstraint("subtotal >= 0", name="chk_order_items_subtotal"),
    )
    op.create_index("idx_order_items_order_id", "order_items", ["order_id"])
    op.create_index("idx_order_items_product_id", "order_items", ["product_id"])
    op.create_index("idx_order_items_variant_id", "order_items", ["variant_id"])

    op.create_table(
        "order_status_histories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("changed_by", sa.Uuid()),
        sa.Column("note", sa.String(1000)),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name="fk_order_status_histories_order", ondelete="CASCADE"
        ),
        sa.CheckConstraint(_ORDER_STATUS_CHECK, name="chk_order_status_histories_status"),
    )
    op.create_index("idx_order_status_histories_order_id", "order_status_histories", ["order_id"])
    op.create_index(
        "idx_order_status_histories_changed_at", "order_status_histories", ["changed_at"]
    )

    op.create_table(
        "order_saga_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("stage", sa.String(40), nullable=False),
        sa.Column("level", sa.String(10), nullable=False),
        sa.Column("message", sa.String(1000), nullable=False),
        sa.Column("source_service", sa.String(20), nullable=False),
        sa.Column("target_service", sa.String(20)),
        sa.Column("error_detail", sa.String(1000)),
        sa.Column("retry_count", sa.Integer()),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name="fk_order_saga_logs_order", ondelete="CASCADE"
        ),
    )
    op.create_index("idx_order_saga_logs_order_id", "order_saga_logs", ["order_id"])
    op.create_index("idx_order_saga_logs_occurred_at", "order_saga_logs", ["occurred_at"])

    op.create_table(
        "reconciliation_settings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("interval_ms", sa.Integer(), nullable=False),
        sa.Column("stuck_threshold_minutes", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.Uuid()),
    )
    # The only row of this table. Admins change it, nothing inserts another one.
    op.execute(
        "INSERT INTO reconciliation_settings "
        "(id, interval_ms, stuck_threshold_minutes, max_attempts, updated_at) "
        "VALUES (gen_random_uuid(), 60000, 2, 3, now() AT TIME ZONE 'UTC')"
    )

    op.create_table(
        "checkout_idempotency_keys",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("response_body", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uk_checkout_idempotency_keys_user_key"
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name="fk_checkout_idempotency_keys_order",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "idx_checkout_idempotency_keys_expires_at", "checkout_idempotency_keys", ["expires_at"]
    )

    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("aggregate_type", sa.String(50), nullable=False),
        sa.Column("aggregate_id", sa.Uuid(), nullable=False),
        sa.Column("exchange", sa.String(100), nullable=False),
        sa.Column("routing_key", sa.String(100), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=False),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("sent_at", sa.DateTime()),
        sa.CheckConstraint(
            "status IN ('PENDING', 'SENT', 'FAILED')", name="chk_outbox_events_status"
        ),
    )
    op.create_index(
        "idx_outbox_events_pending_next_attempt_at",
        "outbox_events",
        ["next_attempt_at"],
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.create_index("idx_outbox_events_aggregate_id", "outbox_events", ["aggregate_id"])


def downgrade() -> None:
    for table in (
        "outbox_events",
        "checkout_idempotency_keys",
        "reconciliation_settings",
        "order_saga_logs",
        "order_status_histories",
        "order_items",
        "orders",
    ):
        op.drop_table(table)
