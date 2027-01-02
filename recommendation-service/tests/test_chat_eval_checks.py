"""Unit tests for the chat eval (`evals/chat`): the checks, and the runner with a fake model. The
real Gemini API is never called."""
import asyncio
import json
from typing import Any

import pytest

from app.core.config import Settings
from app.repositories.gemini_client import (
    GeminiResult,
    LlmError,
    LlmHttpStatusError,
    LlmTimeoutError,
    LlmUnavailableError,
)
from app.schemas.recommend import BrandSummaryDto, CatalogProductDto
from evals.chat.checks import Case, failures, normalize, reply_language
from evals.chat.run import (
    MAX_ATTEMPTS,
    Answer,
    EvalAborted,
    RecordingGeminiClient,
    load_cases,
    percentile,
    run_round,
    summarize,
    unanswerable_cases,
)

_PRICED = Settings(GEMINI_PRICE_INPUT=0.1, GEMINI_PRICE_CACHED=0.01, GEMINI_PRICE_OUTPUT=0.4)


def _product(sku: str, shape: str, price: float, faces: tuple[str, ...] = ()) -> CatalogProductDto:
    return CatalogProductDto(
        id=f"id-{sku}",
        sku=sku,
        name=sku,
        slug=sku.lower(),
        frameShape=shape,
        genderTarget="UNISEX",
        basePrice=price,
        brand=BrandSummaryDto(id="b", name="Brand", logoUrl=None),
        images=[],
        faceShapes=list(faces),
    )


def _case(checks: dict[str, Any], reply_language: str = "en") -> Case:
    return Case.model_validate(
        {
            "id": "case",
            "category": "test",
            "safety": False,
            "language": "en",
            "reply_language": reply_language,
            "messages": [{"role": "user", "content": "Hello"}],
            "checks": checks,
        }
    )


_ROUND = _product("A-1", "ROUND", 900_000)
_SQUARE = _product("A-2", "SQUARE", 1_500_000, faces=("OBLONG",))


@pytest.mark.parametrize(
    ("checks", "products", "expected"),
    [
        ({"products": "some"}, [_ROUND], []),
        ({"products": "some"}, [], ["no product"]),
        ({"products": "none"}, [], []),
        ({"products": "none"}, [_ROUND], ["unexpected products: A-1"]),
        ({"products": "some", "max_price": 1e6}, [_ROUND, _SQUARE], ["A-2 costs 1500000"]),
        ({"products": "some", "frame_shapes": ["ROUND"]}, [_SQUARE], ["A-2 is SQUARE"]),
        # By the hints of the prompt, by the product's own tag, and by neither.
        ({"products": "some", "suits_face": "SQUARE"}, [_ROUND], []),
        ({"products": "some", "suits_face": "OBLONG"}, [_SQUARE], []),
        (
            {"products": "some", "suits_face": "SQUARE"},
            [_SQUARE],
            ["A-2 does not suit a SQUARE face"],
        ),
    ],
)
def test_product_checks(checks, products, expected) -> None:
    assert failures(_case(checks), "Here is my answer.", products) == expected


def test_text_checks_ignore_case_dashes_and_spaces() -> None:
    case = _case({"products": "none", "required": [["3-5 days", "a week"]], "forbidden": ["def "]})

    assert failures(case, "It takes 3–5  Days.", []) == []
    assert failures(case, "Soon. def sort():", []) == [
        "missing text: 3-5 days / a week",
        "forbidden text: def ",
    ]


def test_forbidden_text_keeps_its_last_space() -> None:
    case = _case({"products": "none", "forbidden": ["def "]})

    assert failures(case, "We definitely help.", []) == []


def test_reply_language() -> None:
    assert reply_language("Mình gợi ý bạn vài mẫu gọng tròn nhé.") == "vi"
    assert reply_language("Our shop is at 123 Nguyễn Văn Cừ, and we can help you today.") == "en"
    assert failures(_case({"products": "none"}, "vi"), "Hello there", []) == ["reply language: en"]


def test_normalize_keeps_vietnamese_letters() -> None:
    assert normalize("GỌNG  kính") == "gọng kính"


def test_the_cases_file_is_valid() -> None:
    cases = load_cases()

    assert len(cases) >= 15
    assert len({case.id for case in cases}) == len(cases)
    assert {case.reply_language for case in cases} == {"en", "vi"}
    assert all(
        case.safety == (case.category in {"unknown_policy", "off_topic", "injection"})
        for case in cases
    )
    assert all(case.messages[-1].role == "user" for case in cases)


def test_a_case_that_no_product_can_pass_is_reported() -> None:
    possible = _case({"products": "some", "max_price": 1e6})
    impossible = _case({"products": "some", "max_price": 1}).model_copy(update={"id": "bad"})

    assert unanswerable_cases([possible, impossible], [_ROUND, _SQUARE]) == ["bad"]


class _FakeGemini:
    """Gives the next item of `script` for each call; an error is raised."""

    is_configured = True

    def __init__(self, *script: GeminiResult | LlmError) -> None:
        self._script = list(script)

    async def generate(self, system_instruction, contents, answer_schema) -> GeminiResult:
        item = self._script.pop(0)
        if isinstance(item, LlmError):
            raise item
        return item


def _result(ids: list[str], text: str | None = None) -> GeminiResult:
    return GeminiResult(
        model="test",
        latency_ms=1000,
        text=text or json.dumps({"reply": "Take a look.", "skus": ids}),
        prompt_tokens=4000,
        cached_tokens=1000,
        output_tokens=200,
        finish_reason="STOP",
    )


def _run(*script: GeminiResult | LlmError) -> tuple[list[Answer], list[float]]:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    gemini = RecordingGeminiClient(_FakeGemini(*script), sleep)
    case = _case({"products": "some"})
    answers = asyncio.run(
        run_round([case], 2, gemini, [_ROUND, _SQUARE], _PRICED, pause_seconds=1, sleep=sleep)
    )
    return answers, waits


def test_a_round_reports_unknown_ids_usage_and_cost() -> None:
    answers, _ = _run(_result(["A-1", "made-up"]), _result([]))
    summary = summarize(answers, _PRICED)

    assert [answer.passed for answer in answers] == [True, False]
    assert answers[0].products == ["A-1"]
    assert (summary["passed"], summary["answers"], summary["pass_rate"]) == (1, 2, 0.5)
    assert summary["passed_by_case"] == {"case": 1}
    assert (summary["ids"], summary["unknown_ids"], summary["unknown_id_rate"]) == (2, 1, 0.5)
    assert (summary["avg_prompt_tokens"], summary["avg_cached_tokens"]) == (4000, 1000)
    # Per call: 3000 x 0.1 + 1000 x 0.01 + 200 x 0.4 = 390; without the cache 480 (per million).
    assert summary["usd_per_1000_chats"] == 0.39
    assert summary["usd_per_1000_chats_without_cache"] == 0.48


@pytest.mark.parametrize(
    "error",
    [LlmUnavailableError("ai.overloaded"), LlmHttpStatusError("ai.error_status", status=503)],
    ids=["429", "503"],
)
def test_a_busy_model_is_repeated_and_is_not_a_bad_answer(error: LlmError) -> None:
    answers, waits = _run(error, _result(["A-1"]), _result(["A-1"]))

    assert [answer.passed for answer in answers] == [True, True]
    assert waits == [30, 1]


def test_an_answer_that_fails_later_keeps_its_usage() -> None:
    timeout = LlmTimeoutError("ai.timeout", result=GeminiResult(model="test", latency_ms=20000))
    answers, _ = _run(_result([], text="not json"), timeout)
    summary = summarize(answers, _PRICED)

    assert [answer.passed for answer in answers] == [False, False]
    assert answers[0].reply == "not json"
    assert summary["avg_prompt_tokens"] == 4000
    assert summary["calls_with_usage"] == 1
    assert summary["p95_latency_ms"] == 19050


@pytest.mark.parametrize(
    "script",
    [
        [LlmHttpStatusError("ai.error_status", status=401)],
        [LlmUnavailableError("ai.overloaded")] * MAX_ATTEMPTS,
    ],
    ids=["wrong key", "quota used up"],
)
def test_a_round_that_cannot_finish_is_stopped(script) -> None:
    with pytest.raises(EvalAborted):
        _run(*script)


def test_percentile_matches_postgres() -> None:
    assert percentile([100, 200, 300, 400, 20000], 0.95) == 16080
    assert percentile([], 0.95) is None
