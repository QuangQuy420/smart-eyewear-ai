"""Checkout: turns selected cart items into a PENDING order and starts the saga.

The cart (Redis) and the products (HTTP) are read before the database transaction starts. The
transaction writes the order, its first saga event and the `Idempotency-Key` together, so a retry
or a concurrent duplicate can never create a second order. Reasons: ADR 0003.
"""
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError

from app.core.clock import utc_now
from app.core.config import SagaChaosMode
from app.core.errors import AppError, BadRequestError, CartChangedError, ConflictError
from app.core.i18n import Message
from app.db.enums import OrderStatus, PaymentStatus, SagaLogStage, SagaParty
from app.db.models import CheckoutIdempotencyKey, Order, OrderItem
from app.db.session import SessionFactory
from app.repositories.cart_store import CartItem
from app.repositories.idempotency_repository import IdempotencyRepository
from app.repositories.product_client import ProductClient
from app.schemas.cart import CartChangedItem
from app.schemas.order import CheckoutRequest, CheckoutResponse
from app.schemas.product import Product
from app.services.cart_service import CartService, unavailable_reason
from app.services.saga_writer import SagaWriter, change_status

logger = logging.getLogger(__name__)

_MAX_KEY_LENGTH = 100
_KEY_LIFETIME = timedelta(hours=24)


@dataclass(frozen=True)
class CheckoutResult:
    response: CheckoutResponse
    # True when `response` is the stored answer of an earlier request with the same key.
    replayed: bool


class CheckoutService:
    def __init__(
        self,
        session_factory: SessionFactory,
        carts: CartService,
        products: ProductClient,
        chaos_mode: SagaChaosMode,
    ) -> None:
        self._session_factory = session_factory
        self._carts = carts
        self._products = products
        self._chaos_mode = chaos_mode

    async def checkout(
        self, user_id: UUID, idempotency_key: str | None, request: CheckoutRequest
    ) -> CheckoutResult:
        """Runs at most once per user and key. The same key with another body is a conflict.
        Without a key, a repeated request creates another order."""
        if not idempotency_key or not idempotency_key.strip():
            logger.warning("Checkout of user %s has no Idempotency-Key", user_id)
            order = await self._build_order(user_id, request)
            return CheckoutResult(await self._save(order), replayed=False)
        if len(idempotency_key) > _MAX_KEY_LENGTH:
            raise BadRequestError("checkout.keyTooLong", max=_MAX_KEY_LENGTH)

        request_hash = hash_request(request)
        replay = await self._replay(user_id, idempotency_key, request_hash)
        if replay is not None:
            return replay
        try:
            order = await self._build_order(user_id, request)
            return CheckoutResult(
                await self._save(order, idempotency_key, request_hash), replayed=False
            )
        except (AppError, IntegrityError):
            # A concurrent request with this key may have won: the unique constraint stopped this
            # one, or the winner's payment already took the items out of the cart.
            replay = await self._replay(user_id, idempotency_key, request_hash)
            if replay is None:
                raise
            return replay

    async def _replay(
        self, user_id: UUID, idempotency_key: str, request_hash: str
    ) -> CheckoutResult | None:
        """The stored answer for this key, or None when the key is free."""
        async with self._session_factory.begin() as session:
            keys = IdempotencyRepository(session)
            stored = await keys.find(user_id, idempotency_key)
            if stored is None:
                return None
            if stored.expires_at <= utc_now():
                # Still there only because the cleanup job has not run yet.
                await keys.delete(stored.id)
                return None
        if stored.request_hash != request_hash:
            raise ConflictError("checkout.keyReused")
        logger.info("Replaying the checkout of order %s", stored.order_id)
        return CheckoutResult(
            CheckoutResponse.model_validate(stored.response_body), replayed=True
        )

    async def _build_order(self, user_id: UUID, request: CheckoutRequest) -> Order:
        """A new order with current prices. Raises `CartChangedError` with every item whose price
        or availability is not what the user saw."""
        cart = await self._carts.get_existing(user_id)
        selected_ids = set(request.variant_ids)
        selected = [item for item in cart.items if item.variant_id in selected_ids]
        if {item.variant_id for item in selected} != selected_ids:
            raise BadRequestError("checkout.itemsNotInCart")

        products = await self._products.get_all(item.product_id for item in selected)
        expected_prices = request.expected_unit_prices or {}
        items: list[OrderItem] = []
        changed: list[CartChangedItem] = []
        for cart_item in selected:
            expected = expected_prices.get(cart_item.variant_id)
            result = _check_item(
                cart_item,
                products[cart_item.product_id],
                cart_item.unit_price if expected is None else expected,
            )
            if isinstance(result, CartChangedItem):
                changed.append(result)
            else:
                items.append(result)
        if changed:
            await self._refresh_cart(user_id)
            raise CartChangedError(
                "checkout.cartChanged",
                details=[item.model_dump(mode="json", by_alias=True) for item in changed],
            )

        order = Order(
            id=uuid4(),
            order_code=_new_order_code(),
            user_id=user_id,
            total_amount=sum((item.subtotal for item in items), Decimal(0)),
            payment_status=PaymentStatus.UNPAID,
            payment_method=request.payment_method,
            receiver_name=request.receiver_name,
            receiver_phone=request.receiver_phone,
            shipping_address=request.shipping_address,
            note=request.note,
            items=items,
        )
        change_status(order, OrderStatus.PENDING, Message("order.created"), changed_by=user_id)
        return order

    async def _refresh_cart(self, user_id: UUID) -> None:
        """Show the new state when the user reloads the cart. Only best effort: the 409 is the
        important answer."""
        try:
            await self._carts.refresh(user_id)
        except (AppError, RedisError) as exc:
            logger.warning("Cannot refresh the cart of user %s: %s", user_id, exc)

    async def _save(
        self, order: Order, idempotency_key: str | None = None, request_hash: str = ""
    ) -> CheckoutResponse:
        response = CheckoutResponse(
            order_id=order.id,
            order_code=order.order_code,
            total_amount=order.total_amount,
            order_status=order.status,
            payment_id=None,
            payment_status=order.payment_status,
            payment_url=None,
        )
        async with self._session_factory.begin() as session:
            session.add(order)
            # The rows below reference the order.
            await session.flush()
            writer = SagaWriter(session, self._chaos_mode)
            writer.log(
                order, SagaLogStage.CREATED, Message("order.created"), SagaParty.ORDER_SERVICE
            )
            writer.request_stock(order)
            if idempotency_key is not None:
                now = utc_now()
                # When a concurrent request with this key is about to commit, Postgres makes this
                # insert wait and then fail, which rolls back the order and its event as well.
                session.add(
                    CheckoutIdempotencyKey(
                        id=uuid4(),
                        user_id=order.user_id,
                        idempotency_key=idempotency_key,
                        request_hash=request_hash,
                        order_id=order.id,
                        response_body=response.model_dump(mode="json", by_alias=True),
                        created_at=now,
                        expires_at=now + _KEY_LIFETIME,
                    )
                )
        return response


def _check_item(
    cart_item: CartItem, product: Product | None, expected_price: Decimal
) -> OrderItem | CartChangedItem:
    variant = product.variant(cart_item.variant_id) if product else None
    price = product.unit_price(variant) if product and variant else None
    reason = unavailable_reason(product, variant, cart_item.quantity)
    if product is None or variant is None or price is None or reason or price != expected_price:
        return CartChangedItem(
            product_id=cart_item.product_id,
            variant_id=cart_item.variant_id,
            product_name=cart_item.product_name,
            cart_unit_price=expected_price,
            current_unit_price=price,
            available=reason is None,
            unavailable_reason=reason,
        )
    return OrderItem(
        id=uuid4(),
        product_id=cart_item.product_id,
        variant_id=variant.id,
        product_name=product.name,
        sku_variant=variant.sku_variant,
        color=variant.color,
        color_hex=variant.color_hex,
        size=variant.size,
        product_image_url=cart_item.product_image_url,
        unit_price=price,
        quantity=cart_item.quantity,
        subtotal=price * cart_item.quantity,
    )


def hash_request(request: CheckoutRequest) -> str:
    """SHA-256 of the whole request. Differences without a meaning (order of the ids, `1.0` and
    `1.00`, a blank note) give the same hash."""
    canonical = request.model_dump(mode="json", by_alias=True)
    canonical["variantIds"] = sorted(canonical["variantIds"])
    canonical["note"] = request.note if request.note and request.note.strip() else None
    canonical["expectedUnitPrices"] = {
        str(variant_id): None if price is None else str(price.normalize())
        for variant_id, price in (request.expected_unit_prices or {}).items()
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()


def _new_order_code() -> str:
    return f"ORD-{time.time_ns() // 1_000_000}-{uuid4().hex[:6].upper()}"
