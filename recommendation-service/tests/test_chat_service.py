"""Unit tests for `ChatService.chat` (`POST /chat`).

The boundaries are small fakes: the product client (`list_catalog`), the Gemini client
(`is_configured` + `generate`) and the usage recorder. No network — the real Gemini API is never called.
"""
import asyncio
import json
from typing import Any

import pytest

from app.core.config import Settings
from app.core.i18n import MESSAGES, Language, language_var
from app.db.models import LlmCallStatus
from app.repositories.gemini_client import (
    GeminiResult,
    LlmBadResponseError,
    LlmError,
    LlmHttpStatusError,
    LlmTimeoutError,
    LlmUnavailableError,
)
from app.schemas.chat import ChatMessage, ChatRequest, ChatResponse
from app.schemas.common import ApiResponse
from app.schemas.recommend import (
    BrandSummaryDto,
    CatalogProductDto,
    CatalogVariantDto,
    FaceShape,
    FrameShape,
    ProductImageDto,
)
from app.services.chat_service import (
    ChatService,
    ModelAnswer,
    build_answer_schema,
    build_system_instruction,
    parse_model_answer,
    pick_products,
)

_SETTINGS = Settings(CHAT_CATALOG_MAX_PRODUCTS=200, CHAT_MAX_PRODUCTS=4)


def _pid(n: int) -> str:
    return f"00000000-0000-0000-0000-00000000000{n}"


def _product(n: int) -> CatalogProductDto:
    return CatalogProductDto(
        id=_pid(n),
        sku=f"SKU-{n}",
        name=f"Frame {n}",
        slug=f"frame-{n}",
        frameShape="SQUARE",
        genderTarget="UNISEX",
        materialType="ACETATE",
        basePrice=1_000_000.0 + n,
        brand=BrandSummaryDto(id=f"brand-{n}", name=f"Brand {n}", logoUrl=None),
        images=[
            ProductImageDto(
                id=f"img-{n}",
                variantId=None,
                imageUrl=f"http://img/{n}.jpg",
                isThumbnail=True,
                sortOrder=0,
            )
        ],
        faceShapes=[],
        variants=[CatalogVariantDto(color="black")],
    )


_CATALOG = [_product(n) for n in range(1, 7)]


class _FakeProductClient:
    def __init__(self, catalog: list[CatalogProductDto]) -> None:
        self._catalog = catalog

    async def list_catalog(self) -> list[CatalogProductDto]:
        return list(self._catalog)


class _FakeRecorder:
    def __init__(self) -> None:
        self.calls: list[tuple[LlmCallStatus, GeminiResult]] = []

    async def record(self, status: LlmCallStatus, result: GeminiResult) -> None:
        self.calls.append((status, result))


class _FakeGeminiClient:
    def __init__(self, answer: str | LlmError) -> None:
        self._answer = answer
        self.calls: list[tuple[str, list[tuple[str, str]]]] = []
        self.schemas: list[dict[str, Any]] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def generate(
        self,
        system_instruction: str,
        contents: list[tuple[str, str]],
        answer_schema: dict[str, Any],
    ) -> GeminiResult:
        self.calls.append((system_instruction, contents))
        self.schemas.append(answer_schema)
        if isinstance(self._answer, LlmError):
            raise self._answer
        return GeminiResult(model="fake-model", latency_ms=5, text=self._answer)


def _request(*messages: tuple[str, str]) -> ChatRequest:
    return ChatRequest(messages=[ChatMessage(role=r, content=c) for r, c in messages])


def test_chat_returns_the_reply_and_the_mapped_catalog_products() -> None:
    answer = json.dumps(
        {"reply": "Square frames suit a round face, take a look.", "skus": ["SKU-2", "SKU-1"]}
    )
    gemini = _FakeGeminiClient(answer)
    service = ChatService(_FakeProductClient(_CATALOG), gemini, _SETTINGS, _FakeRecorder())

    response = asyncio.run(
        service.chat(
            _request(
                ("user", "Hello"),
                ("assistant", "Hi, how can I help?"),
                ("user", "Which frames suit a round face?"),
            )
        )
    )

    assert response.success is True
    assert response.data.reply == "Square frames suit a round face, take a look."
    assert [p.id for p in response.data.products] == [_pid(2), _pid(1)]
    card = response.data.products[0].model_dump(mode="json")
    assert card == {
        "id": _pid(2),
        "sku": "SKU-2",
        "name": "Frame 2",
        "slug": "frame-2",
        "frameShape": "SQUARE",
        "basePrice": 1_000_002.0,
        "brand": {"id": "brand-2", "name": "Brand 2", "logoUrl": None},
        "images": [
            {
                "id": "img-2",
                "variantId": None,
                "imageUrl": "http://img/2.jpg",
                "isThumbnail": True,
                "sortOrder": 0,
                "kind": "GALLERY",
            }
        ],
    }
    # One Gemini call: the SKUs are in the prompt, not the long UUIDs; `assistant` is sent as `model`.
    assert len(gemini.calls) == 1
    system_instruction, contents = gemini.calls[0]
    assert all(f"\n{product.sku} | " in system_instruction for product in _CATALOG)
    assert not any(product.id in system_instruction for product in _CATALOG)
    assert contents == [
        ("user", "Hello"),
        ("model", "Hi, how can I help?"),
        ("user", "Which frames suit a round face?"),
    ]


def test_chat_drops_unknown_and_duplicate_skus_and_caps_products_at_4() -> None:
    answer = json.dumps(
        {
            "reply": "Here are some frames for you.",
            "skus": [
                "not-in-catalog",
                "SKU-5",
                "SKU-5",
                " SKU-3 ",
                _pid(4),
                "SKU-1",
                "SKU-6",
                "SKU-2",
            ],
        }
    )
    service = ChatService(_FakeProductClient(_CATALOG), _FakeGeminiClient(answer), _SETTINGS, _FakeRecorder())

    response = asyncio.run(service.chat(_request(("user", "Suggest some frames"))))

    assert [p.id for p in response.data.products] == [_pid(5), _pid(3), _pid(1), _pid(6)]


def test_the_catalog_order_does_not_change_the_prompt() -> None:
    reversed_catalog = list(reversed(_CATALOG))

    assert build_system_instruction(reversed_catalog, 4, "en") == build_system_instruction(
        _CATALOG, 4, "en"
    )


def test_the_catalog_is_cut_before_it_is_sorted() -> None:
    gemini = _FakeGeminiClient('{"reply": "Hi", "skus": []}')
    settings = Settings(CHAT_CATALOG_MAX_PRODUCTS=2)
    catalog = [_product(5), _product(3), _product(1)]
    service = ChatService(_FakeProductClient(catalog), gemini, settings, _FakeRecorder())

    asyncio.run(service.chat(_request(("user", "Hello"))))

    prompt = gemini.calls[0][0]
    # The schema allows exactly the products of the table.
    assert gemini.schemas[0]["properties"]["skus"]["items"]["enum"] == ["SKU-3", "SKU-5"]
    # The first two products are kept (the newest ones), then shown in SKU order.
    assert prompt.index("SKU-3 | ") < prompt.index("SKU-5 | ")
    assert "SKU-1 | " not in prompt


def _shown_skus(max_price: Any) -> list[str]:
    """SKUs of the reply for the products 1-6, which cost 1,000,001 to 1,000,006."""
    answer = json.dumps(
        {"maxPrice": max_price, "reply": "Here you are.", "skus": ["SKU-6", "SKU-2", "SKU-3"]}
    )
    service = ChatService(
        _FakeProductClient(_CATALOG), _FakeGeminiClient(answer), _SETTINGS, _FakeRecorder()
    )
    response = asyncio.run(service.chat(_request(("user", "Suggest some frames"))))
    shown = [product.sku for product in response.data.products]
    assert (response.data.reply == "Here you are.") == bool(shown)
    return shown


def test_products_above_the_budget_are_dropped_and_the_limit_itself_is_allowed() -> None:
    assert _shown_skus(1_000_003) == ["SKU-2", "SKU-3"]
    assert _shown_skus(500_000) == []


@pytest.mark.parametrize("max_price", [None, 0, -5, 1, "1000000", True, float("nan"), float("inf"), 10**400, [1]]
)
def test_a_missing_or_wrong_budget_does_not_hide_products(max_price: Any) -> None:
    assert _shown_skus(max_price) == ["SKU-6", "SKU-2", "SKU-3"]


@pytest.mark.parametrize(
    ("model_language", "request_language", "expected"),
    [
        ("English", "vi", "en"),
        ("Vietnamese", "en", "vi"),
        # No fixed text in this language, or no language at all: the language of the request.
        ("French", "vi", "vi"),
        (None, "en", "en"),
    ],
)
def test_a_fixed_text_replaces_the_reply_when_every_product_is_dropped(
    model_language: Any, request_language: Language, expected: Language
) -> None:
    answer = {
        "replyLanguage": model_language,
        "maxPrice": 500_000,
        "reply": "Here are some great options for you!",
        "skus": ["SKU-1", "SKU-2"],
    }
    service = ChatService(
        _FakeProductClient(_CATALOG), _FakeGeminiClient(json.dumps(answer)), _SETTINGS, _FakeRecorder()
    )

    async def chat() -> ApiResponse[ChatResponse]:
        language_var.set(request_language)
        return await service.chat(_request(("user", "Suggest some frames")))

    data = asyncio.run(chat()).data

    assert (data.reply, data.products) == (MESSAGES[expected]["chat.picks_do_not_fit"], [])


@pytest.mark.parametrize("skus", [[], [""], ["none"]])
def test_the_reply_stays_when_the_model_named_no_real_product(skus: list[str]) -> None:
    answer = {"maxPrice": 500_000, "reply": "Returns within 7 days.", "skus": skus}
    service = ChatService(
        _FakeProductClient(_CATALOG), _FakeGeminiClient(json.dumps(answer)), _SETTINGS, _FakeRecorder()
    )

    response = asyncio.run(service.chat(_request(("user", "Can I return a frame?"))))

    assert response.data.reply == "Returns within 7 days."


def test_the_prompt_uses_the_language_of_the_request() -> None:
    gemini = _FakeGeminiClient('{"reply": "Hi", "skus": []}')
    service = ChatService(_FakeProductClient(_CATALOG), gemini, _SETTINGS, _FakeRecorder())

    async def chat() -> ApiResponse[ChatResponse]:
        language_var.set("vi")
        return await service.chat(_request(("user", "Hello")))

    # No product was named, so the reply of the model stays.
    assert asyncio.run(chat()).data.reply == "Hi"
    assert gemini.calls[0][0] == build_system_instruction(_CATALOG, 4, "vi")


def test_an_answer_with_only_a_reply_and_skus_is_still_read() -> None:
    answer = parse_model_answer('{"reply": "Hi", "skus": ["SKU-1"]}')

    assert answer == ModelAnswer("Hi", ["SKU-1"])


@pytest.mark.parametrize(
    ("face", "wanted", "shown"),
    [
        # SKU-1 is tagged for a square face, SKU-2 is round (a hint for it), SKU-3 is neither.
        ("SQUARE", [], ["SKU-1", "SKU-2"]),
        ("SQUARE", ["RIMLESS"], ["SKU-1", "SKU-2", "SKU-3"]),
        ("SQUARE", ["AVIATOR"], ["SKU-1", "SKU-2"]),
        ("UNKNOWN", [], ["SKU-1", "SKU-2", "SKU-3"]),
        ("TRIANGLE", "RIMLESS", ["SKU-1", "SKU-2", "SKU-3"]),
        (["SQUARE"], [None, {}], ["SKU-1", "SKU-2", "SKU-3"]),
    ],
)
def test_products_wrong_for_the_face_are_dropped_unless_the_customer_asked_for_the_shape(
    face: Any, wanted: Any, shown: list[str]
) -> None:
    catalog = [
        _product(1).model_copy(
            update={"frameShape": FrameShape.WAYFARER, "faceShapes": [FaceShape.SQUARE]}
        ),
        _product(2).model_copy(update={"frameShape": FrameShape.ROUND}),
        _product(3).model_copy(update={"frameShape": FrameShape.RIMLESS}),
    ]
    answer = parse_model_answer(
        json.dumps(
            {
                "faceShape": face,
                "wantedFrameShapes": wanted,
                "reply": "Here you are.",
                "skus": ["SKU-1", "SKU-2", "SKU-3"],
            }
        )
    )

    assert [product.sku for product in pick_products(catalog, answer, 4)] == shown


def test_a_dear_product_does_not_use_up_a_place() -> None:
    picked = pick_products(
        _CATALOG, ModelAnswer("Hi", ["SKU-6", "SKU-1", "SKU-2"], max_price=1_000_002), 2
    )

    assert [product.sku for product in picked] == ["SKU-1", "SKU-2"]


def test_the_answer_schema_allows_only_skus_as_the_model_sees_them() -> None:
    odd = [_product(1).model_copy(update={"sku": sku}) for sku in ("B-2", "A|1", "A/1", " ")]

    schema = build_answer_schema(odd)

    assert list(schema["properties"]) == schema["required"]
    # What the model understood is written before the reply and the products.
    assert schema["required"][-2:] == ["reply", "skus"]
    # No repeated and no empty value: Gemini can refuse the whole request for these.
    assert schema["properties"]["skus"]["items"] == {"type": "string", "enum": ["A/1", "B-2"]}


def test_an_empty_catalog_gives_a_schema_without_enum() -> None:
    assert build_answer_schema([])["properties"]["skus"]["items"] == {"type": "string"}


def test_a_sku_with_a_column_separator_still_matches() -> None:
    product = _product(1).model_copy(update={"sku": "A|1"})

    assert [p.sku for p in pick_products([product], ModelAnswer("Hi", ["A/1"]), 4)] == ["A|1"]


def test_system_instruction_names_the_request_language_and_keeps_the_store_facts() -> None:
    english = build_system_instruction(_CATALOG, 4, "en")
    vietnamese = build_system_instruction(_CATALOG, 4, "vi")

    assert "When that language is unclear, answer in English." in english
    assert "When that language is unclear, answer in Vietnamese." in vietnamese
    # Page names are the ones the customer sees on the website.
    assert '"My orders"' in english
    assert '"Đơn hàng của tôi"' in vietnamese
    for fact in ("7 days", "12 months", "1–3 days", "3–5 days", "1900 6868", "8:00 – 21:00"):
        assert fact in english
        assert fact in vietnamese


def _recorded(answer: str | LlmError) -> tuple[list[tuple[LlmCallStatus, GeminiResult]], bool]:
    """The recorded calls of one chat, and whether the chat raised an `LlmError`."""
    recorder = _FakeRecorder()
    service = ChatService(
        _FakeProductClient(_CATALOG), _FakeGeminiClient(answer), _SETTINGS, recorder
    )
    try:
        asyncio.run(service.chat(_request(("user", "Hello"))))
    except LlmError:
        return recorder.calls, True
    return recorder.calls, False


def test_chat_records_one_ok_call_for_a_good_answer() -> None:
    calls, failed = _recorded('{"reply": "Hi", "skus": []}')

    assert failed is False
    assert [(status, result.model) for status, result in calls] == [
        (LlmCallStatus.OK, "fake-model")
    ]


@pytest.mark.parametrize(
    "text",
    ["this is not json", "[" * 100_000, '{"reply": "hi \\ud83d", "skus": []}'],
    ids=["text", "deep", "half an emoji"],
)
def test_chat_records_a_bad_answer_when_the_text_cannot_be_used(text: str) -> None:
    calls, failed = _recorded(text)

    assert failed is True
    assert [status for status, _ in calls] == [LlmCallStatus.BAD_ANSWER]


@pytest.mark.parametrize(
    ("error_type", "status"),
    [
        (LlmTimeoutError, LlmCallStatus.TIMEOUT),
        (LlmUnavailableError, LlmCallStatus.UNAVAILABLE),
        (LlmHttpStatusError, LlmCallStatus.HTTP_ERROR),
        (LlmBadResponseError, LlmCallStatus.BAD_ANSWER),
    ],
)
def test_chat_records_a_failed_call_and_keeps_its_error(
    error_type: type[LlmError], status: LlmCallStatus
) -> None:
    result = GeminiResult(model="fake-model", latency_ms=7)

    calls, failed = _recorded(error_type("ai.invalid_response", result=result))

    assert failed is True
    assert calls == [(status, result)]
