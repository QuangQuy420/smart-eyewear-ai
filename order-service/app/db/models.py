"""ORM models of `order_db`. The schema itself is owned by the Alembic migrations."""
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Dialect,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.clock import utc_now
from app.db.enums import (
    OrderStatus,
    OutboxStatus,
    PaymentStatus,
    SagaLogLevel,
    SagaLogStage,
    SagaParty,
)
from app.db.session import Base


class UtcDateTime(TypeDecorator[datetime]):
    """Aware datetime in Python, UTC in a TIMESTAMP (without time zone) column."""

    impl = DateTime(timezone=False)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class EnumText(TypeDecorator[StrEnum]):
    """A `StrEnum` stored as its value in a VARCHAR column."""

    impl = String
    cache_ok = True

    def __init__(self, enum: type[StrEnum], length: int) -> None:
        super().__init__(length)
        self.enum = enum

    def process_bind_param(self, value: StrEnum | None, dialect: Dialect) -> str | None:
        return None if value is None else self.enum(value).value

    def process_result_value(self, value: str | None, dialect: Dialect) -> StrEnum | None:
        return None if value is None else self.enum(value)


def _values(enum: type[StrEnum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("total_amount >= 0", name="chk_orders_total_amount"),
        CheckConstraint(
            f"payment_status IN ({_values(PaymentStatus)})", name="chk_orders_payment_status"
        ),
        CheckConstraint(f"status IN ({_values(OrderStatus)})", name="chk_orders_status"),
        Index("idx_orders_user_id", "user_id"),
        Index("idx_orders_status", "status"),
        Index("idx_orders_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    order_code: Mapped[str] = mapped_column(String(50), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(19, 2), server_default=text("0"))
    status: Mapped[OrderStatus] = mapped_column(EnumText(OrderStatus, 30))
    payment_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    payment_method: Mapped[str | None] = mapped_column(String(30))
    payment_status: Mapped[PaymentStatus] = mapped_column(
        EnumText(PaymentStatus, 30), server_default=text("'UNPAID'")
    )
    receiver_name: Mapped[str] = mapped_column(String(150))
    receiver_phone: Mapped[str] = mapped_column(String(20))
    shipping_address: Mapped[str] = mapped_column(String(500))
    note: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now, onupdate=utc_now)
    transaction_code: Mapped[str | None] = mapped_column(String(100))
    # Retry bookkeeping of the reconciliation job for an order stuck in the saga.
    reconciliation_attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0")
    )
    last_reconciliation_attempt_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    reconciliation_exhausted: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    # Set when the outbox gave up on `stock.release.requested`: the reconciliation job sends it
    # again, otherwise the reserved stock would never come back.
    stock_release_pending: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    version: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    # Only for bank transfers: how long the order waits for the customer's money.
    payment_deadline: Mapped[datetime | None] = mapped_column(UtcDateTime)

    items: Mapped[list["OrderItem"]] = relationship(back_populates="order")
    status_histories: Mapped[list["OrderStatusHistory"]] = relationship(
        back_populates="order", order_by="OrderStatusHistory.changed_at"
    )

    # Optimistic locking: an UPDATE based on an old version raises StaleDataError. HTTP answers 409,
    # the saga consumer and the jobs load the order again and retry.
    __mapper_args__ = {
        "version_id_col": version,
        "version_id_generator": lambda current: 0 if current is None else current + 1,
    }


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("unit_price >= 0", name="chk_order_items_unit_price"),
        CheckConstraint("quantity > 0", name="chk_order_items_quantity"),
        CheckConstraint("subtotal >= 0", name="chk_order_items_subtotal"),
        Index("idx_order_items_order_id", "order_id"),
        Index("idx_order_items_product_id", "product_id"),
        Index("idx_order_items_variant_id", "variant_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE", name="fk_order_items_order")
    )
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    product_name: Mapped[str] = mapped_column(String(255))
    product_image_url: Mapped[str | None] = mapped_column(String(1000))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(19, 2))
    quantity: Mapped[int] = mapped_column(Integer)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(19, 2))
    variant_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    sku_variant: Mapped[str | None] = mapped_column(String(100))
    color: Mapped[str | None] = mapped_column(String(100))
    size: Mapped[str | None] = mapped_column(String(100))
    color_hex: Mapped[str | None] = mapped_column(String(7))

    order: Mapped[Order] = relationship(back_populates="items")


class OrderStatusHistory(Base):
    """Status changes the customer sees. `note` is a stored note (see `app/core/notes.py`)."""

    __tablename__ = "order_status_histories"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({_values(OrderStatus)})", name="chk_order_status_histories_status"
        ),
        Index("idx_order_status_histories_order_id", "order_id"),
        Index("idx_order_status_histories_changed_at", "changed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE", name="fk_order_status_histories_order")
    )
    status: Mapped[OrderStatus] = mapped_column(EnumText(OrderStatus, 30))
    changed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    note: Mapped[str | None] = mapped_column(String(1000))
    changed_at: Mapped[datetime] = mapped_column(UtcDateTime)

    order: Mapped[Order] = relationship(back_populates="status_histories")


class OrderSagaLog(Base):
    """Technical timeline of an order for admins. Gets an entry on every saga step, also when the
    order status does not change. `message` and `error_detail` are stored notes."""

    __tablename__ = "order_saga_logs"
    __table_args__ = (
        Index("idx_order_saga_logs_order_id", "order_id"),
        Index("idx_order_saga_logs_occurred_at", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE", name="fk_order_saga_logs_order")
    )
    stage: Mapped[SagaLogStage] = mapped_column(EnumText(SagaLogStage, 40))
    level: Mapped[SagaLogLevel] = mapped_column(EnumText(SagaLogLevel, 10))
    message: Mapped[str] = mapped_column(String(1000))
    source_service: Mapped[SagaParty] = mapped_column(EnumText(SagaParty, 20))
    target_service: Mapped[SagaParty | None] = mapped_column(EnumText(SagaParty, 20))
    error_detail: Mapped[str | None] = mapped_column(String(1000))
    # Attempts so far, only on reconciliation and outbox entries.
    retry_count: Mapped[int | None] = mapped_column(Integer)
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime)


class ReconciliationSettings(Base):
    """Single row. The reconciliation job reads it on every wake-up."""

    __tablename__ = "reconciliation_settings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    interval_ms: Mapped[int] = mapped_column(Integer)
    stuck_threshold_minutes: Mapped[int] = mapped_column(Integer)
    max_attempts: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)


class CheckoutIdempotencyKey(Base):
    """An `Idempotency-Key` with the response to replay, written in the transaction of its order.
    The unique constraint makes a concurrent duplicate roll back its own order."""

    __tablename__ = "checkout_idempotency_keys"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "idempotency_key", name="uk_checkout_idempotency_keys_user_key"
        ),
        Index("idx_checkout_idempotency_keys_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    idempotency_key: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE", name="fk_checkout_idempotency_keys_order")
    )
    response_body: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)


class OutboxEvent(Base):
    """An event to publish, written in the transaction of the change that caused it. `id` is also
    the AMQP message id, the same on every retry."""

    __tablename__ = "outbox_events"
    __table_args__ = (
        CheckConstraint(f"status IN ({_values(OutboxStatus)})", name="chk_outbox_events_status"),
        Index(
            "idx_outbox_events_pending_next_attempt_at",
            "next_attempt_at",
            postgresql_where=text("status = 'PENDING'"),
        ),
        Index("idx_outbox_events_aggregate_id", "aggregate_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    aggregate_type: Mapped[str] = mapped_column(String(50))
    aggregate_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    exchange: Mapped[str] = mapped_column(String(100))
    routing_key: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[OutboxStatus] = mapped_column(
        EnumText(OutboxStatus, 20), server_default=text("'PENDING'")
    )
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    next_attempt_at: Mapped[datetime] = mapped_column(UtcDateTime)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    sent_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
