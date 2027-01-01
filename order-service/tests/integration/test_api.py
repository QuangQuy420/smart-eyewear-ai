"""The HTTP contract through the real application, without the background work."""
import httpx
import pytest
from factories import ADMIN_ID, PRODUCT_ID, USER_ID, VARIANT_ID, make_order

from app.core.i18n import Message
from app.db.enums import OrderStatus
from app.main import app
from app.repositories.order_repository import OrderRepository
from app.services.saga_writer import change_status

VI = {"Accept-Language": "vi"}


@pytest.fixture
async def client(session_factory, redis):
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://test") as http,
    ):
        yield http


async def test_health(client):
    response = await client.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


async def test_error_envelope_in_both_languages(client):
    path = f"/api/v1/admin/orders/{ADMIN_ID}"

    english = await client.get(path)
    vietnamese = await client.get(path, headers=VI)

    assert english.status_code == 404
    assert english.json() == {
        "success": False,
        "message": "Order not found",
        "error": {"code": "NOT_FOUND", "details": None},
    }
    assert vietnamese.json()["message"] == "Không tìm thấy đơn hàng"


async def test_unexpected_error_is_answered_and_not_raised(client, monkeypatch):
    async def fail(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(OrderRepository, "get", fail)

    response = await client.get(
        f"/api/v1/admin/orders/{ADMIN_ID}", headers={**VI, "X-Request-Id": "request-1"}
    )

    assert response.status_code == 500
    assert response.headers["X-Request-Id"] == "request-1"
    assert response.json() == {
        "success": False,
        "message": "Đã xảy ra lỗi trong hệ thống",
        "error": {"code": "INTERNAL_ERROR", "details": None},
    }


async def test_invalid_body_names_every_field(client):
    response = await client.post(f"/api/v1/users/{USER_ID}/checkout", json={"variantIds": []})

    error = response.json()["error"]
    assert (response.status_code, error["code"]) == (400, "VALIDATION_FAILED")
    assert error["details"].keys() == {
        "receiverName",
        "receiverPhone",
        "shippingAddress",
        "paymentMethod",
        "variantIds",
    }


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/api/v1/carts/xyz", 400, "VALIDATION_FAILED"),
        ("GET", "/api/v1/admin/orders?limit=101", 400, "VALIDATION_FAILED"),
        ("GET", "/api/v1/admin/orders?status=NOPE", 400, "VALIDATION_FAILED"),
        ("PUT", "/api/v1/admin/saga-settings", 400, "BAD_REQUEST"),
        ("GET", "/nope", 404, "NOT_FOUND"),
        ("DELETE", "/api/v1/admin/orders", 405, "BAD_REQUEST"),
        (
            "GET",
            f"/internal/v1/users/{USER_ID}/purchased-products/{PRODUCT_ID}",
            403,
            "INVALID_INTERNAL_KEY",
        ),
    ],
)
async def test_error_codes(client, method, path, status, code):
    response = await client.request(method, path)
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)


async def test_path_parameter_is_named_as_in_the_url(client):
    response = await client.get("/api/v1/carts/xyz")
    assert response.json()["error"]["details"].keys() == {"userId"}


async def test_replayed_checkout_has_the_header(client, monkeypatch, products):
    services = app.state.services
    monkeypatch.setattr(services.carts, "_products", products)
    monkeypatch.setattr(services.checkout, "_products", products)
    item = {"productId": str(PRODUCT_ID), "variantId": str(VARIANT_ID), "quantity": 1}
    added = await client.post(f"/api/v1/carts/{USER_ID}/items", json=item)
    assert added.status_code == 201
    body = {
        "receiverName": "An",
        "receiverPhone": "0912345678",
        "shippingAddress": "1 Le Loi",
        "paymentMethod": "CARD",
        "variantIds": [str(VARIANT_ID)],
    }
    headers = {"Idempotency-Key": "key-1"}
    path = f"/api/v1/users/{USER_ID}/checkout"

    first = await client.post(path, json=body, headers=headers)
    second = await client.post(path, json=body, headers=headers)

    assert (first.status_code, second.status_code) == (201, 201)
    assert "Idempotent-Replayed" not in first.headers
    assert second.headers["Idempotent-Replayed"] == "true"
    assert second.json() == first.json()
    assert first.json()["data"]["totalAmount"] == 1_050_000


async def test_history_notes_follow_the_language_of_the_reader(client, session_factory):
    order = make_order()
    change_status(order, OrderStatus.AWAITING_PAYMENT, Message("order.awaitingPayment"))
    async with session_factory.begin() as session:
        session.add(order)
    path = f"/api/v1/users/{USER_ID}/orders/{order.id}"

    notes = [
        (await client.get(path, headers=headers)).json()["data"]["statusHistories"][0]["note"]
        for headers in ({}, VI)
    ]

    assert notes == [
        "Stock reserved, waiting for payment",
        "Đã giữ hàng thành công, chờ thanh toán",
    ]


async def test_lost_update_is_a_409(client, session_factory, monkeypatch):
    order = make_order()
    async with session_factory.begin() as session:
        session.add(order)
    original = OrderRepository.get

    async def get(self, order_id, user_id=None):
        loaded = await original(self, order_id, user_id)
        async with session_factory.begin() as other:
            (await other.get(type(loaded), order_id)).transaction_code = "changed"
        return loaded

    monkeypatch.setattr(OrderRepository, "get", get)

    response = await client.post(
        f"/api/v1/users/{USER_ID}/orders/{order.id}/cancel", json={"reason": "x"}
    )

    assert (response.status_code, response.json()["error"]["code"]) == (409, "CONFLICT")
