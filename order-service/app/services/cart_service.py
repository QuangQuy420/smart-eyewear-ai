"""The shopping cart: a Redis value per user with a snapshot of every product in it."""
import json
import logging
from decimal import Decimal
from uuid import UUID, uuid4

from pydantic import ValidationError

from app.core.errors import BadRequestError, NotFoundError
from app.messaging import topology
from app.messaging.broker import Broker, PublishFailed
from app.repositories.cart_store import Cart, CartItem, CartStore
from app.repositories.product_client import ProductClient
from app.schemas.cart import (
    AddCartItemRequest,
    CartItemResponse,
    CartItemUnavailableReason,
    CartRefreshResponse,
    CartResponse,
)
from app.schemas.product import PUBLISHED, Product, ProductVariant
from app.services.saga_writer import behavior_event

logger = logging.getLogger(__name__)

_MAX_ITEM_QUANTITY = 99
_BEHAVIOR_PUBLISH_TIMEOUT_SECONDS = 1


class CartService:
    def __init__(self, store: CartStore, products: ProductClient, broker: Broker) -> None:
        self._store = store
        self._products = products
        self._broker = broker

    async def get(self, user_id: UUID) -> CartResponse:
        return to_response(await self._get_or_empty(user_id))

    async def get_existing(self, user_id: UUID) -> Cart:
        """Raises `NotFoundError` when the cart is missing or empty."""
        cart = await self._store.get(user_id)
        if cart is None or not cart.items:
            raise NotFoundError("cart.notFound")
        return cart

    async def add_item(self, user_id: UUID, request: AddCartItemRequest) -> CartResponse:
        _check_quantity(request.quantity)
        product = await self._products.get(request.product_id)
        variant = _orderable_variant(product, request.variant_id)
        async with self._store.lock(user_id):
            cart = await self._get_or_empty(user_id)
            item = cart.item(request.variant_id)
            quantity = request.quantity + (item.quantity if item else 0)
            _check_quantity(quantity)
            _check_stock(variant, quantity)
            if item is None:
                item = CartItem(
                    product_id=request.product_id, variant_id=request.variant_id, quantity=quantity
                )
                cart.items.append(item)
            item.quantity = quantity
            _apply_product(item, product)
            await self._store.save(cart)
        await self._publish_add_to_cart(user_id, request)
        return to_response(cart)

    async def update_item(self, user_id: UUID, variant_id: UUID, quantity: int) -> CartResponse:
        _check_quantity(quantity)
        # Read without the lock, only to know the product: no HTTP call under the lock.
        item = _existing_item(await self.get_existing(user_id), variant_id)
        product = await self._products.get(item.product_id)
        _check_stock(_orderable_variant(product, variant_id), quantity)
        async with self._store.lock(user_id):
            cart = await self.get_existing(user_id)
            item = _existing_item(cart, variant_id)
            item.quantity = quantity
            _apply_product(item, product)
            await self._store.save(cart)
        return to_response(cart)

    async def remove_item(self, user_id: UUID, variant_id: UUID) -> CartResponse:
        async with self._store.lock(user_id):
            cart = await self.get_existing(user_id)
            cart.items.remove(_existing_item(cart, variant_id))
            await self._save_or_delete(cart)
        return to_response(cart)

    async def remove_items(self, user_id: UUID, variant_ids: list[UUID]) -> None:
        """Take out what was ordered and leave the rest."""
        async with self._store.lock(user_id):
            cart = await self._store.get(user_id)
            if cart is None:
                return
            cart.items = [item for item in cart.items if item.variant_id not in variant_ids]
            await self._save_or_delete(cart)

    async def clear(self, user_id: UUID) -> None:
        # Locked, so that a concurrent change cannot write the cart back after the delete.
        async with self._store.lock(user_id):
            await self._store.delete(user_id)

    async def refresh(self, user_id: UUID) -> CartRefreshResponse:
        """Update every item from the current product data."""
        snapshot = await self._get_or_empty(user_id)
        if not snapshot.items:
            return CartRefreshResponse(cart=to_response(snapshot), changed_variant_ids=[])
        products = await self._products.get_all(item.product_id for item in snapshot.items)
        changed_variant_ids = []
        async with self._store.lock(user_id):
            cart = await self._get_or_empty(user_id)
            changed = False
            for item in cart.items:
                # An item added since the snapshot waits for the next refresh.
                if item.product_id not in products:
                    continue
                before = item.model_copy()
                _apply_product(item, products[item.product_id])
                changed = changed or item != before
                if (item.unit_price, item.available) != (before.unit_price, before.available):
                    changed_variant_ids.append(item.variant_id)
            if changed:
                await self._store.save(cart)
        return CartRefreshResponse(cart=to_response(cart), changed_variant_ids=changed_variant_ids)

    async def sync_product(self, product_id: UUID) -> None:
        """Apply the current state of one product to every cart that holds it. Safe to repeat. A
        failure of product-service propagates, so that the event is delivered again and no item is
        marked unavailable by mistake."""
        product = (await self._products.get_all([product_id]))[product_id]
        async for user_id in self._store.user_ids():
            try:
                await self._sync_cart(user_id, product_id, product)
            except ValidationError:
                logger.exception("Skipping the unreadable cart of user %s", user_id)

    async def _sync_cart(self, user_id: UUID, product_id: UUID, product: Product | None) -> None:
        # Checked without the lock first: most carts do not hold this product.
        cart = await self._store.get(user_id)
        if cart is None or all(item.product_id != product_id for item in cart.items):
            return
        async with self._store.lock(user_id):
            cart = await self._store.get(user_id)
            if cart is None:
                return
            before = cart.model_copy(deep=True)
            for item in cart.items:
                if item.product_id == product_id:
                    _apply_product(item, product)
            if cart.items != before.items:
                await self._store.save_in_background(cart)

    async def _get_or_empty(self, user_id: UUID) -> Cart:
        return await self._store.get(user_id) or Cart(user_id=user_id)

    async def _save_or_delete(self, cart: Cart) -> None:
        if cart.items:
            await self._store.save(cart)
        else:
            await self._store.delete(cart.user_id)

    async def _publish_add_to_cart(self, user_id: UUID, request: AddCartItemRequest) -> None:
        """Best effort: the recommendations can miss one event, the customer's click must work."""
        event_id = uuid4()
        event = behavior_event(
            event_id,
            "ADD_TO_CART",
            user_id,
            request.product_id,
            {"variantId": str(request.variant_id), "quantity": request.quantity},
        )
        try:
            await self._broker.publish(
                topology.BEHAVIOR_EXCHANGE,
                topology.BEHAVIOR_ADD_TO_CART,
                json.dumps(event).encode(),
                str(event_id),
                timeout=_BEHAVIOR_PUBLISH_TIMEOUT_SECONDS,
            )
        except PublishFailed as exc:
            logger.warning("Lost an ADD_TO_CART event of user %s: %s", user_id, exc)


def unavailable_reason(
    product: Product | None, variant: ProductVariant | None, quantity: int
) -> CartItemUnavailableReason | None:
    """Why an item cannot be ordered now, or None when it can."""
    if product is None or product.status != PUBLISHED:
        return CartItemUnavailableReason.PRODUCT_UNAVAILABLE
    if variant is None:
        return CartItemUnavailableReason.VARIANT_REMOVED
    stock = variant.stock or 0
    if stock <= 0:
        return CartItemUnavailableReason.OUT_OF_STOCK
    if quantity > stock:
        return CartItemUnavailableReason.INSUFFICIENT_STOCK
    return None


def to_response(cart: Cart) -> CartResponse:
    counted = [item for item in cart.items if item.available]
    return CartResponse(
        user_id=cart.user_id,
        items=[
            CartItemResponse(**item.model_dump(), subtotal=item.subtotal) for item in cart.items
        ],
        total_quantity=sum(item.quantity for item in counted),
        total_amount=sum((item.subtotal for item in counted), Decimal(0)),
        created_at=cart.created_at,
        updated_at=cart.updated_at,
    )


def _apply_product(item: CartItem, product: Product | None) -> None:
    """Refresh the snapshot and the availability of an item. `product` is None when
    product-service does not know it any more; the old snapshot then stays visible."""
    variant = product.variant(item.variant_id) if product else None
    if product is not None and variant is not None:
        item.product_name = product.name
        item.sku_variant = variant.sku_variant
        item.color = variant.color
        item.color_hex = variant.color_hex
        item.size = variant.size
        item.product_image_url = product.image_url(variant.id)
        item.base_price = product.base_price or Decimal(0)
        item.extra_price = variant.extra_price or Decimal(0)
        item.unit_price = product.unit_price(variant)
    item.unavailable_reason = unavailable_reason(product, variant, item.quantity)
    item.available = item.unavailable_reason is None
    item.available_stock = (variant.stock if variant else None) or 0


def _orderable_variant(product: Product, variant_id: UUID) -> ProductVariant:
    if product.id is None:
        raise BadRequestError("product.invalidId")
    if product.status != PUBLISHED:
        raise BadRequestError("product.notForSale")
    if product.base_price is None:
        raise BadRequestError("product.noPrice")
    if product.base_price < 0:
        raise BadRequestError("product.invalidPrice")
    if not product.variants:
        raise NotFoundError("product.noVariants")
    variant = product.variant(variant_id)
    if variant is None:
        raise NotFoundError("product.variantNotFound")
    return variant


def _existing_item(cart: Cart, variant_id: UUID) -> CartItem:
    item = cart.item(variant_id)
    if item is None:
        raise NotFoundError("cart.itemNotFound")
    return item


def _check_quantity(quantity: int) -> None:
    if not 1 <= quantity <= _MAX_ITEM_QUANTITY:
        raise BadRequestError("cart.quantityRange", max=_MAX_ITEM_QUANTITY)


def _check_stock(variant: ProductVariant, quantity: int) -> None:
    stock = variant.stock or 0
    if quantity > stock:
        raise BadRequestError("cart.insufficientStock", stock=stock)
