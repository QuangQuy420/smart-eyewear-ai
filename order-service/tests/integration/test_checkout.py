import asyncio
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from factories import PRODUCT_ID, USER_ID, VARIANT_ID, make_product
from sqlalchemy import func, select, update

from app.core.clock import utc_now
from app.core.errors import BadRequestError, CartChangedError, ConflictError, NotFoundError
from app.db.models import CheckoutIdempotencyKey, Order, OrderSagaLog, OutboxEvent
from app.jobs.idempotency_cleanup import IdempotencyCleanupJob
from app.schemas.cart import AddCartItemRequest
from app.schemas.order import CheckoutRequest


def request(**fields):
    return CheckoutRequest(
        **{
            "receiver_name": "An",
            "receiver_phone": "0912345678",
            "shipping_address": "1 Le Loi",
            "payment_method": "CARD",
            "variant_ids": [VARIANT_ID],
            **fields,
        }
    )


@pytest.fixture(autouse=True)
async def filled_cart(carts):
    await carts.add_item(
        USER_ID, AddCartItemRequest(product_id=PRODUCT_ID, variant_id=VARIANT_ID, quantity=2)
    )


@pytest.fixture
def count(session_factory):
    async def _count(model):
        async with session_factory() as session:
            return await session.scalar(select(func.count()).select_from(model))

    return _count


async def test_checkout_saves_the_order_with_its_first_event(
    checkout_service, session_factory, carts
):
    result = await checkout_service.checkout(USER_ID, "key-1", request())

    assert result.response.total_amount == Decimal(2_100_000)
    async with session_factory() as session:
        [event] = await session.scalars(select(OutboxEvent))
        stages = set(await session.scalars(select(OrderSagaLog.stage)))
    assert event.routing_key == "stock.reserve.requested"
    assert event.payload["orderId"] == str(result.response.order_id)
    assert event.payload["items"] == [{"variantId": str(VARIANT_ID), "quantity": 2}]
    assert stages == {"CREATED", "STOCK_RESERVE_REQUESTED"}
    assert (await carts.get(USER_ID)).total_quantity == 2, "the cart is kept until the payment"


async def test_same_key_returns_the_first_response(checkout_service, count):
    first = await checkout_service.checkout(USER_ID, "key-1", request(note=""))
    second = await checkout_service.checkout(USER_ID, "key-1", request(note=None))

    assert (first.replayed, second.replayed) == (False, True)
    assert second.response == first.response
    assert (await count(Order), await count(OutboxEvent)) == (1, 1)


async def test_same_key_with_another_body_is_a_conflict(checkout_service, count):
    await checkout_service.checkout(USER_ID, "key-1", request())

    with pytest.raises(ConflictError) as error:
        await checkout_service.checkout(USER_ID, "key-1", request(note="other"))

    assert error.value.message.key == "checkout.keyReused"
    assert await count(Order) == 1


async def test_concurrent_requests_with_one_key_create_one_order(checkout_service, count):
    results = await asyncio.gather(
        *(checkout_service.checkout(USER_ID, "key-1", request()) for _ in range(6))
    )

    assert len({result.response.order_id for result in results}) == 1
    assert [result.replayed for result in results].count(False) == 1
    assert (await count(Order), await count(OutboxEvent)) == (1, 1)


async def test_replay_works_after_the_items_left_the_cart(checkout_service, carts):
    first = await checkout_service.checkout(USER_ID, "key-1", request())
    await carts.clear(USER_ID)

    assert (await checkout_service.checkout(USER_ID, "key-1", request())).response == first.response
    with pytest.raises(NotFoundError):
        await checkout_service.checkout(USER_ID, "key-2", request())


async def test_expired_key_can_be_used_again(checkout_service, session_factory, count):
    await checkout_service.checkout(USER_ID, "key-1", request())
    async with session_factory.begin() as session:
        await session.execute(
            update(CheckoutIdempotencyKey).values(expires_at=utc_now() - timedelta(minutes=1))
        )

    result = await checkout_service.checkout(USER_ID, "key-1", request(note="other"))

    assert not result.replayed
    assert (await count(Order), await count(CheckoutIdempotencyKey)) == (2, 1)


async def test_cleanup_deletes_only_expired_keys(checkout_service, session_factory, count):
    await checkout_service.checkout(USER_ID, "old", request())
    async with session_factory.begin() as session:
        await session.execute(
            update(CheckoutIdempotencyKey).values(expires_at=utc_now() - timedelta(minutes=1))
        )
    await checkout_service.checkout(USER_ID, "new", request())

    await IdempotencyCleanupJob(session_factory).run()

    assert await count(CheckoutIdempotencyKey) == 1


async def test_changed_price_is_reported_and_nothing_is_ordered(
    checkout_service, carts, products, count
):
    products.products[PRODUCT_ID] = make_product(price=1_200_000)

    with pytest.raises(CartChangedError) as error:
        await checkout_service.checkout(USER_ID, "key-1", request())

    assert error.value.details == [
        {
            "productId": str(PRODUCT_ID),
            "variantId": str(VARIANT_ID),
            "productName": "Round frame",
            "cartUnitPrice": 1_050_000,
            "currentUnitPrice": 1_250_000,
            "available": True,
            "unavailableReason": None,
        }
    ]
    assert (await count(Order), await count(CheckoutIdempotencyKey)) == (0, 0)
    assert (await carts.get(USER_ID)).items[0].unit_price == 1_250_000
    # The user accepts the new price: the same key is still free.
    accepted = request(expected_unit_prices={VARIANT_ID: 1_250_000})
    assert not (await checkout_service.checkout(USER_ID, "key-1", accepted)).replayed


async def test_price_the_user_saw_wins_over_a_synced_cart(checkout_service, carts, products):
    products.products[PRODUCT_ID] = make_product(price=1_200_000)
    await carts.sync_product(PRODUCT_ID)

    with pytest.raises(CartChangedError) as error:
        await checkout_service.checkout(
            USER_ID, "key-1", request(expected_unit_prices={VARIANT_ID: 1_050_000})
        )

    assert error.value.details[0]["cartUnitPrice"] == 1_050_000


async def test_lost_stock_is_reported(checkout_service, products):
    products.products[PRODUCT_ID] = make_product(stock=1)

    with pytest.raises(CartChangedError) as error:
        await checkout_service.checkout(USER_ID, "key-1", request())

    assert error.value.details[0]["unavailableReason"] == "INSUFFICIENT_STOCK"


async def test_selected_variant_must_be_in_the_cart(checkout_service):
    with pytest.raises(BadRequestError) as error:
        await checkout_service.checkout(USER_ID, "key-1", request(variant_ids=[uuid4()]))

    assert error.value.message.key == "checkout.itemsNotInCart"
