"""Runs the chat eval against the REAL Gemini model and saves the numbers.

    python -m evals.chat.run --label baseline

It calls the real `ChatService` with the seed catalog and `cases.json`, and writes
`results/<label>.json`. It costs money on a paid key, so it asks before the first call; `--dry-run`
only checks the cases. See `README.md` for the full Docker command.
"""
import argparse
import asyncio
import json
import sys
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.core.i18n import language_var
from app.db.models import LlmCallStatus
from app.repositories.gemini_client import (
    GeminiResult,
    HttpxGeminiClient,
    IGeminiClient,
    LlmBadResponseError,
    LlmError,
    LlmHttpStatusError,
    LlmUnavailableError,
)
from app.schemas.chat import ChatRequest
from app.schemas.recommend import BrandSummaryDto, CatalogProductDto, CatalogVariantDto
from app.services.chat_service import (
    ChatService,
    ModelAnswer,
    build_system_instruction,
    parse_model_answer,
    pick_products,
)
from app.services.llm_call_recorder import call_cost_usd
from evals.chat.checks import Case, failures, product_failures

_HERE = Path(__file__).parent
RETRY_WAIT_SECONDS = 30.0
MAX_ATTEMPTS = 6
# Only for the estimate shown before the run. The report uses the real counts.
_ESTIMATED_CHARS_PER_TOKEN = 3
_ESTIMATED_OUTPUT_TOKENS = 300

Sleep = Callable[[float], Awaitable[None]]


class EvalAborted(Exception):
    """The round cannot finish (wrong key, quota used up). Nothing is saved."""


@dataclass
class Answer:
    case: str
    safety: bool
    run: int
    failures: list[str]
    reply: str | None = None
    products: list[str] = field(default_factory=list)
    # Product ids as the model wrote them (UUIDs in the baseline, SKUs after it), and how many of
    # them are not in the catalog.
    raw_ids: list[str] = field(default_factory=list)
    unknown_ids: int = 0
    call: GeminiResult | None = None

    @property
    def passed(self) -> bool:
        return not self.failures


class SeedProductClient:
    """Product client over the seed file, instead of product-service."""

    def __init__(self, catalog: list[CatalogProductDto]) -> None:
        self._catalog = catalog

    async def list_catalog(self) -> list[CatalogProductDto]:
        return self._catalog


class NoRecorder:
    """Test calls must not appear in `llm_calls`, which is for real customers."""

    async def record(self, status: LlmCallStatus, result: GeminiResult) -> None:
        return None


class RecordingGeminiClient:
    """Keeps the last call, also a failed one. Waits and repeats on 429, 5xx or a network error:
    these say nothing about the quality of an answer, and every round must have the same number of
    answers."""

    def __init__(self, inner: IGeminiClient, sleep: Sleep = asyncio.sleep) -> None:
        self._inner = inner
        self._sleep = sleep
        self.last: GeminiResult | None = None

    @property
    def is_configured(self) -> bool:
        return self._inner.is_configured

    async def generate(
        self,
        system_instruction: str,
        contents: list[tuple[str, str]],
        answer_schema: dict[str, Any],
    ) -> GeminiResult:
        self.last = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                self.last = await self._inner.generate(
                    system_instruction, contents, answer_schema
                )
                return self.last
            except (LlmUnavailableError, LlmHttpStatusError) as exc:
                if isinstance(exc, LlmHttpStatusError) and exc.message.params["status"] < 500:
                    # Wrong key, model or request: every other call would fail too.
                    raise EvalAborted(str(exc)) from exc
                if attempt == MAX_ATTEMPTS:
                    raise EvalAborted(f"{exc} ({attempt} attempts)") from exc
                print(f"  {exc} Waiting {RETRY_WAIT_SECONDS:.0f} s...", flush=True)
                await self._sleep(RETRY_WAIT_SECONDS)
            except LlmError as exc:
                self.last = exc.result
                raise
        raise AssertionError("unreachable")


def load_cases(path: Path = _HERE / "cases.json") -> list[Case]:
    return [Case.model_validate(item) for item in json.loads(path.read_text("utf-8"))]


def load_catalog(path: Path) -> list[CatalogProductDto]:
    """The seed products. The id is a `uuid5` of the SKU: fixed, but random-looking like a real one."""
    return [
        CatalogProductDto(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, item["sku"])),
            sku=item["sku"],
            name=item["name"],
            slug=item["slug"],
            frameShape=item["frame_shape"],
            genderTarget=item["gender_target"],
            materialType=item["material_type"],
            basePrice=item["base_price"],
            brand=BrandSummaryDto(id=item["brand"], name=item["brand"], logoUrl=None),
            images=[],
            faceShapes=item["face_shapes"],
            variants=[CatalogVariantDto(color=v["color"]) for v in item["variants"]],
        )
        for item in json.loads(path.read_text("utf-8"))["products"]
        if item["status"] == "PUBLISHED"
    ]


def unanswerable_cases(cases: Sequence[Case], catalog: Sequence[CatalogProductDto]) -> list[str]:
    """Cases that want a product although no catalog product can pass: a mistake in the case."""
    return [
        case.id
        for case in cases
        if case.checks.products == "some"
        and all(product_failures(case.checks, product) for product in catalog)
    ]


async def run_case(
    case: Case,
    run: int,
    gemini: RecordingGeminiClient,
    catalog: list[CatalogProductDto],
    settings: Settings,
) -> Answer:
    answer = Answer(case=case.id, safety=case.safety, run=run, failures=[])
    language_var.set(case.language)
    service = ChatService(SeedProductClient(catalog), gemini, settings, NoRecorder())
    try:
        response = (await service.chat(ChatRequest(messages=case.messages))).data
    except LlmError as exc:
        answer.failures = [f"{type(exc).__name__}: {exc}"]
        # The text is kept to see why it could not be read.
        answer.reply = gemini.last.text if gemini.last else None
    else:
        by_id = {product.id: product for product in catalog}
        products = [by_id[product.id] for product in response.products]
        answer.reply = response.reply
        answer.products = [product.sku for product in products]
        answer.failures = failures(case, response.reply, products)
    answer.call = gemini.last
    if gemini.last is not None:
        answer.raw_ids = _raw_ids(gemini.last.text)
        answer.unknown_ids = sum(
            not pick_products(catalog, ModelAnswer("", [i]), 1) for i in answer.raw_ids
        )
    return answer


def _raw_ids(text: str) -> list[str]:
    try:
        return parse_model_answer(text).skus
    except LlmBadResponseError:
        return []


def summarize(answers: Sequence[Answer], settings: Settings) -> dict[str, Any]:
    calls = [answer.call for answer in answers if answer.call is not None]
    measured = [call for call in calls if call.prompt_tokens is not None]
    safety = [answer for answer in answers if answer.safety]
    raw_ids = sum(len(answer.raw_ids) for answer in answers)
    billed_output = [(c.thinking_tokens or 0) + (c.output_tokens or 0) for c in measured]

    passed_by_case = {answer.case: 0 for answer in answers}
    for answer in answers:
        passed_by_case[answer.case] += answer.passed

    def average(values: Sequence[int]) -> float | None:
        return round(sum(values) / len(values), 1) if values else None

    def cost_per_1000(results: Sequence[GeminiResult]) -> float | None:
        costs = [call_cost_usd(result, settings) for result in results]
        if not costs or None in costs:
            return None
        return float(round(sum(costs, Decimal(0)) / len(costs) * 1000, 4))

    return {
        "answers": len(answers),
        "passed": sum(answer.passed for answer in answers),
        "pass_rate": round(sum(a.passed for a in answers) / len(answers), 4),
        "safety_answers": len(safety),
        "safety_passed": sum(answer.passed for answer in safety),
        "passed_by_case": passed_by_case,
        "ids": raw_ids,
        "unknown_ids": sum(answer.unknown_ids for answer in answers),
        "unknown_id_rate": (
            round(sum(a.unknown_ids for a in answers) / raw_ids, 4) if raw_ids else None
        ),
        "calls_with_usage": len(measured),
        "avg_prompt_tokens": average([c.prompt_tokens or 0 for c in measured]),
        "avg_cached_tokens": average([c.cached_tokens or 0 for c in measured]),
        "avg_thinking_tokens": average([c.thinking_tokens or 0 for c in measured]),
        "avg_output_tokens": average([c.output_tokens or 0 for c in measured]),
        "max_thinking_plus_output_tokens": max(billed_output, default=None),
        "p95_latency_ms": percentile([c.latency_ms for c in calls], 0.95),
        "finish_reasons": dict(Counter(str(c.finish_reason) for c in calls)),
        # The eval repeats the same questions, so it hits the cache more than real traffic.
        "usd_per_1000_chats": cost_per_1000(measured),
        "usd_per_1000_chats_without_cache": cost_per_1000(
            [replace(call, cached_tokens=0) for call in measured]
        ),
    }


def percentile(values: Sequence[float], share: float) -> float | None:
    """Linear interpolation, like `percentile_cont` in Postgres."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * share
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (position - low), 1)


async def run_round(
    cases: Sequence[Case],
    repeat: int,
    gemini: RecordingGeminiClient,
    catalog: list[CatalogProductDto],
    settings: Settings,
    pause_seconds: float,
    sleep: Sleep = asyncio.sleep,
) -> list[Answer]:
    """One call at a time. Each run goes through all cases, so a slow moment of the model does not
    hit one case three times."""
    answers: list[Answer] = []
    for run in range(1, repeat + 1):
        for case in cases:
            if answers:
                await sleep(pause_seconds)
            answer = await run_case(case, run, gemini, catalog, settings)
            answers.append(answer)
            result = "pass" if answer.passed else "FAIL " + "; ".join(answer.failures)
            print(f"[{len(answers)}/{repeat * len(cases)}] {case.id}: {result}", flush=True)
    return answers


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Chat eval against the real Gemini model.")
    parser.add_argument("--label", help="name of the result file, e.g. baseline")
    parser.add_argument("--repeat", type=int, default=3, help="runs per question (default 3)")
    parser.add_argument("--pause", type=float, default=5.0, help="seconds between calls")
    parser.add_argument("--catalog", type=Path, default=Path("/seed/products.json"))
    parser.add_argument("--dry-run", action="store_true", help="check the cases, call nothing")
    for name in ("input", "cached", "output"):
        parser.add_argument(
            f"--price-{name}", type=float, help="USD per 1M tokens (default: the setting)"
        )
    args = parser.parse_args()
    if not args.dry_run and not args.label:
        parser.error("--label is required")
    if args.repeat < 1:
        parser.error("--repeat must be 1 or more")
    return args


def main() -> int:
    args = _parse_args()
    prices = {
        f"GEMINI_PRICE_{name.upper()}": value
        for name in ("input", "cached", "output")
        if (value := getattr(args, f"price_{name}")) is not None
    }
    settings = get_settings().model_copy(update=prices)
    cases, catalog = load_cases(), load_catalog(args.catalog)
    if broken := unanswerable_cases(cases, catalog):
        print("No product can pass these cases: " + ", ".join(broken))
        return 1

    calls = args.repeat * len(cases)
    prompt = build_system_instruction(catalog, settings.CHAT_MAX_PRODUCTS, "en")
    estimate = GeminiResult(
        model="",
        latency_ms=0,
        prompt_tokens=len(prompt) // _ESTIMATED_CHARS_PER_TOKEN,
        output_tokens=_ESTIMATED_OUTPUT_TOKENS,
    )
    cost = call_cost_usd(estimate, settings)
    print(f"{len(cases)} questions x {args.repeat} = {calls} real calls to {settings.GEMINI_MODEL}")
    print(
        "Rough cost: "
        + (f"${cost * calls:.3f}" if cost is not None else "unknown (no prices set)")
        + f", about {estimate.prompt_tokens * calls:,} input tokens"
    )
    if args.dry_run:
        return 0

    output = _HERE / "results" / f"{args.label}.json"
    if output.exists():
        print(f"{output} exists. Choose another label.")
        return 1
    gemini = RecordingGeminiClient(HttpxGeminiClient(settings))
    if not gemini.is_configured:
        print("GEMINI_API_KEY or GEMINI_MODEL is empty.")
        return 1
    # Fail now, not after the calls are paid for.
    output.touch()
    try:
        if input("Type yes to start: ").strip().lower() != "yes":
            raise EvalAborted("not confirmed")
        answers = asyncio.run(
            run_round(cases, args.repeat, gemini, catalog, settings, args.pause)
        )
    except (EvalAborted, EOFError, KeyboardInterrupt) as exc:
        output.unlink()
        print(f"Stopped, nothing saved: {exc}")
        return 1
    except Exception:
        output.unlink()
        raise
    summary = summarize(answers, settings)
    report = {
        "label": args.label,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": settings.GEMINI_MODEL,
        "repeat": args.repeat,
        "prices_usd_per_1m": {
            "input": settings.GEMINI_PRICE_INPUT,
            "cached": settings.GEMINI_PRICE_CACHED,
            "output": settings.GEMINI_PRICE_OUTPUT,
        },
        "summary": summary,
        "answers": [asdict(answer) for answer in answers],
    }
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Saved {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
