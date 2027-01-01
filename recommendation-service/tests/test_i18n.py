"""Tests for `app/core/i18n.py` — the two catalogs match, and the texts of one request follow
its `Accept-Language` header.
"""
import asyncio
from string import Formatter

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.i18n import MESSAGES, language_var, parse_accept_language
from app.main import app
from app.repositories.product_client import HttpxProductServiceClient, ProductServiceTimeoutError
from app.schemas.recommend import FaceShape

client = TestClient(app)


def _placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_english_and_vietnamese_have_the_same_keys_and_placeholders() -> None:
    english, vietnamese = MESSAGES["en"], MESSAGES["vi"]

    assert english.keys() == vietnamese.keys()
    for key in english:
        assert _placeholders(english[key]) == _placeholders(vietnamese[key]), key
    assert all(f"face_shape.{shape.value}" in english for shape in FaceShape)


@pytest.mark.parametrize(
    ("header", "language"),
    [
        ("vi", "vi"),
        ("vi-VN,vi;q=0.9,en;q=0.8", "vi"),
        ("VI;q=0.5", "vi"),
        ("en-US,vi;q=0.9", "en"),
        ("fr", "en"),
        ("vietnamese", "en"),
        ("", "en"),
        (None, "en"),
    ],
)
def test_parse_accept_language_uses_the_first_tag(header, language) -> None:
    assert parse_accept_language(header) == language


def test_validation_details_follow_the_request_language() -> None:
    body = {"messages": [{"role": "assistant", "content": "Hi"}]}

    english = client.post("/chat", json=body).json()
    vietnamese = client.post("/chat", json=body, headers={"Accept-Language": "vi"}).json()

    assert english["message"] == "The data is not valid."
    assert english["error"]["details"][0]["message"] == "The last message must be from the user."
    assert vietnamese["message"] == "Dữ liệu không hợp lệ."
    assert vietnamese["error"]["details"][0]["message"] == (
        "Tin nhắn cuối cùng phải là của người dùng."
    )
    assert english["error"]["code"] == vietnamese["error"]["code"] == "VALIDATION_FAILED"


def test_unknown_route_has_a_localized_message() -> None:
    assert client.get("/nope").json()["message"] == "The resource was not found."
    response = client.get("/nope", headers={"Accept-Language": "vi"})
    assert response.json()["message"] == "Không tìm thấy tài nguyên."


def test_a_reused_catalog_failure_is_shown_in_the_language_of_the_later_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []

    async def failing_fetch(self):
        calls.append(1)
        raise ProductServiceTimeoutError("product_service.timeout")

    monkeypatch.setattr(HttpxProductServiceClient, "_fetch_catalog", failing_fetch)

    async def two_requests() -> list[str]:
        product_client = HttpxProductServiceClient(
            Settings(PRODUCT_SERVICE_URL="http://product-service:3002")
        )
        texts = []
        for language in ("en", "vi"):
            language_var.set(language)
            with pytest.raises(ProductServiceTimeoutError) as exc_info:
                await product_client.list_catalog()
            texts.append(exc_info.value.localized())
        return texts

    assert asyncio.run(two_requests()) == [
        "product-service did not respond in time.",
        "product-service không phản hồi kịp thời.",
    ]
    assert len(calls) == 1
