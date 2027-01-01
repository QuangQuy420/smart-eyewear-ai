"""Carts in Redis: one JSON value per user under `cart:{userId}`."""
import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from pydantic import Field
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.clock import utc_now
from app.core.errors import ConflictError
from app.schemas.cart import CartItemUnavailableReason
from app.schemas.common import CamelModel

logger = logging.getLogger(__name__)

_CART_PREFIX = "cart:"
_LOCK_PREFIX = "cart-lock:"
# Covers the two Redis calls made under the lock (3 s timeout each).
_LOCK_TTL_SECONDS = 10
_LOCK_RETRY_DELAY_SECONDS = 0.05
_LOCK_MAX_TRIES = 60
_SCAN_BATCH_SIZE = 100
# Deletes the lock only while it is still ours: it may have expired and gone to another writer.
_RELEASE_LOCK_SCRIPT = (
    "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) "
    "else return 0 end"
)


class CartItem(CamelModel):
    """A product variant in the cart, with a snapshot of its data at the last refresh."""

    product_id: UUID
    variant_id: UUID
    quantity: int
    product_name: str | None = None
    sku_variant: str | None = None
    color: str | None = None
    color_hex: str | None = None
    size: str | None = None
    product_image_url: str | None = None
    base_price: Decimal = Decimal(0)
    extra_price: Decimal = Decimal(0)
    unit_price: Decimal = Decimal(0)
    available: bool = True
    unavailable_reason: CartItemUnavailableReason | None = None
    available_stock: int | None = None

    @property
    def subtotal(self) -> Decimal:
        return self.unit_price * self.quantity


class Cart(CamelModel):
    user_id: UUID
    items: list[CartItem] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def item(self, variant_id: UUID) -> CartItem | None:
        return next((item for item in self.items if item.variant_id == variant_id), None)


class CartStore:
    def __init__(self, redis: Redis, expiration_days: int) -> None:
        self._redis = redis
        self._ttl = timedelta(days=expiration_days)

    async def get(self, user_id: UUID) -> Cart | None:
        value = await self._redis.get(f"{_CART_PREFIX}{user_id}")
        return None if value is None else Cart.model_validate_json(value)

    async def save(self, cart: Cart) -> None:
        """Save a change made by the user: the cart lives for its full lifetime again."""
        cart.updated_at = utc_now()
        await self._redis.set(f"{_CART_PREFIX}{cart.user_id}", _dump(cart), ex=self._ttl)

    async def save_in_background(self, cart: Cart) -> None:
        """Save a change the user did not make: the remaining lifetime stays the same, and a cart
        that expired or was emptied meanwhile is not written back."""
        await self._redis.set(f"{_CART_PREFIX}{cart.user_id}", _dump(cart), xx=True, keepttl=True)

    async def delete(self, user_id: UUID) -> None:
        await self._redis.delete(f"{_CART_PREFIX}{user_id}")

    async def user_ids(self) -> AsyncIterator[UUID]:
        """Users that have a cart. May repeat a user."""
        async for key in self._redis.scan_iter(match=f"{_CART_PREFIX}*", count=_SCAN_BATCH_SIZE):
            try:
                yield UUID(key.removeprefix(_CART_PREFIX))
            except ValueError:
                logger.warning("Ignoring Redis key %s: not a user cart", key)

    @asynccontextmanager
    async def lock(self, user_id: UUID) -> AsyncIterator[None]:
        """Serializes every read-change-write of one cart, so that two clicks, or a click and a
        background sync, do not overwrite each other. Not re-entrant; never call product-service
        under it."""
        key = f"{_LOCK_PREFIX}{user_id}"
        token = str(uuid.uuid4())
        await self._acquire(key, token)
        try:
            yield
        finally:
            try:
                await self._redis.eval(_RELEASE_LOCK_SCRIPT, 1, key, token)
            except RedisError as exc:
                # It expires on its own.
                logger.warning("Cannot release the cart lock %s: %s", key, exc)

    async def _acquire(self, key: str, token: str) -> None:
        for _ in range(_LOCK_MAX_TRIES):
            if await self._redis.set(key, token, nx=True, ex=_LOCK_TTL_SECONDS):
                return
            await asyncio.sleep(_LOCK_RETRY_DELAY_SECONDS)
        raise ConflictError("cart.busy")


def _dump(cart: Cart) -> str:
    return cart.model_dump_json(by_alias=True)
