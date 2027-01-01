import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest
from factories import PRODUCT_ID, USER_ID, VARIANT_ID, make_product

from app.core.errors import BadRequestError, ExternalServiceError, NotFoundError
from app.schemas.cart import AddCartItemRequest

KEY = f"cart:{USER_ID}"


async def add(carts, quantity=1):
    return await carts.add_item(
        USER_ID,
        AddCartItemRequest(product_id=PRODUCT_ID, variant_id=VARIANT_ID, quantity=quantity),
    )


async def test_add_twice_sums_the_quantity_and_restarts_the_ttl(carts, redis, broker):
    await add(carts, 2)
    await redis.expire(KEY, 100)

    cart = await add(carts, 1)

    assert (cart.total_quantity, cart.total_amount) == (3, Decimal(3_150_000))
    assert await redis.ttl(KEY) > 6 * 24 * 3600
    assert [message[1] for message in broker.published] == ["behavior.add_to_cart"] * 2


async def test_add_works_without_a_broker(carts, broker):
    broker.failing.add("*")

    assert (await add(carts)).total_quantity == 1


async def test_concurrent_adds_do_not_overwrite_each_other(carts):
    await asyncio.gather(*(add(carts) for _ in range(8)))

    assert (await carts.get(USER_ID)).total_quantity == 8


async def test_add_is_refused_above_the_stock(carts):
    await add(carts, 9)

    with pytest.raises(BadRequestError) as error:
        await add(carts, 2)

    assert error.value.message.key == "cart.insufficientStock"
    assert (await carts.get(USER_ID)).total_quantity == 9


async def test_removing_the_last_item_deletes_the_cart(carts, redis):
    await add(carts)

    cart = await carts.remove_item(USER_ID, VARIANT_ID)

    assert cart.items == []
    assert not await redis.exists(KEY)
    with pytest.raises(NotFoundError):
        await carts.remove_item(USER_ID, VARIANT_ID)


@pytest.mark.parametrize(
    ("product", "reason"),
    [
        (None, "PRODUCT_UNAVAILABLE"),
        (make_product(status="DRAFT"), "PRODUCT_UNAVAILABLE"),
        (make_product(variant_id=uuid4()), "VARIANT_REMOVED"),
        (make_product(stock=0), "OUT_OF_STOCK"),
        (make_product(stock=1), "INSUFFICIENT_STOCK"),
    ],
)
async def test_refresh_marks_an_item_that_cannot_be_bought(carts, products, product, reason):
    await add(carts, 2)
    products.products = {product.id: product} if product else {}

    result = await carts.refresh(USER_ID)

    [item] = result.cart.items
    assert (item.available, item.unavailable_reason) == (False, reason)
    assert item.product_name == "Round frame"
    assert result.cart.total_amount == 0
    assert result.changed_variant_ids == [VARIANT_ID]
    assert (await carts.refresh(USER_ID)).changed_variant_ids == []


async def test_product_event_updates_carts_but_not_their_ttl(carts, products, redis):
    await add(carts)
    await redis.expire(KEY, 100)
    await redis.set("cart:not-a-user", "x")
    await redis.set(f"cart:{uuid4()}", "not a cart")
    products.products[PRODUCT_ID] = make_product(price=2_000_000)

    await carts.sync_product(PRODUCT_ID)

    assert (await carts.get(USER_ID)).total_amount == 2_050_000
    assert 0 < await redis.ttl(KEY) <= 100


async def test_product_service_failure_does_not_mark_items_unavailable(carts, products):
    await add(carts)
    products.error = ExternalServiceError("productService.failed")

    with pytest.raises(ExternalServiceError):
        await carts.sync_product(PRODUCT_ID)

    assert (await carts.get(USER_ID)).items[0].available
