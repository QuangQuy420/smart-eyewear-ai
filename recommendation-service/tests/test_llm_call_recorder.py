"""Unit tests for `LlmCallRecorder`: the cost of a call, and that a broken database never
changes or holds up the chat answer. The repository scope is a fake, so no database is used."""
import asyncio
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any

import pytest

from app.core.config import Settings
from app.core.request_id import request_id_var
from app.db.models import LlmCallStatus
from app.repositories.gemini_client import GeminiResult
from app.services.llm_call_recorder import LlmCallRecorder, call_cost_usd

_PRICED = Settings(GEMINI_PRICE_INPUT=0.1, GEMINI_PRICE_CACHED=0.01, GEMINI_PRICE_OUTPUT=0.4)


def _result(**counts: Any) -> GeminiResult:
    return GeminiResult(model="test-model", latency_ms=900, text="private answer", **counts)


def test_cost_prices_cached_tokens_lower_and_thinking_as_output() -> None:
    result = _result(prompt_tokens=4000, cached_tokens=1000, thinking_tokens=50, output_tokens=150)

    # 3000 x 0.1 + 1000 x 0.01 + 200 x 0.4 = 390, per million tokens.
    assert call_cost_usd(result, _PRICED) == Decimal("0.00039")


def test_cost_counts_other_missing_tokens_as_zero() -> None:
    assert call_cost_usd(_result(prompt_tokens=4000), _PRICED) == Decimal("0.0004")


def test_cost_is_unknown_without_a_prompt_count() -> None:
    assert call_cost_usd(_result(output_tokens=100), _PRICED) is None


@pytest.mark.parametrize("missing", ["INPUT", "CACHED", "OUTPUT"])
def test_cost_is_unknown_and_not_zero_when_a_price_is_missing(missing: str) -> None:
    settings = _PRICED.model_copy(update={f"GEMINI_PRICE_{missing}": None})

    assert call_cost_usd(_result(prompt_tokens=4000), settings) is None


def test_a_free_price_gives_a_cost_of_zero() -> None:
    settings = Settings(GEMINI_PRICE_INPUT=0, GEMINI_PRICE_CACHED=0, GEMINI_PRICE_OUTPUT=0)

    assert call_cost_usd(_result(prompt_tokens=4000), settings) == 0


def test_the_service_settings_load_from_a_fresh_env_example() -> None:
    settings = Settings(_env_file=".env.example")

    assert settings.GEMINI_PRICE_INPUT is None


class _FakeRepository:
    def __init__(self, on_add: Callable[[], Any] | None = None) -> None:
        self.rows: list[tuple] = []
        self._on_add = on_add

    async def add(self, *row: Any) -> None:
        if self._on_add is not None:
            await self._on_add()
        self.rows.append(row)


def _recorder(repository: _FakeRepository, timeout_seconds: float = 1.0) -> LlmCallRecorder:
    @asynccontextmanager
    async def scope() -> AsyncIterator[_FakeRepository]:
        yield repository

    return LlmCallRecorder(_PRICED, scope=scope, timeout_seconds=timeout_seconds)


def test_record_saves_status_cost_and_request_id() -> None:
    repository = _FakeRepository()
    result = _result(prompt_tokens=4000)

    async def run() -> None:
        request_id_var.set("request-12345")
        await _recorder(repository).record(LlmCallStatus.OK, result)

    asyncio.run(run())

    assert repository.rows == [(LlmCallStatus.OK, result, Decimal("0.0004"), "request-12345")]


def test_a_failing_database_does_not_raise() -> None:
    async def fail() -> None:
        raise ConnectionError("database is down")

    asyncio.run(_recorder(_FakeRepository(fail)).record(LlmCallStatus.OK, _result()))


def test_a_hanging_database_that_is_slow_to_cancel_does_not_hold_the_answer() -> None:
    async def hang() -> None:
        try:
            await asyncio.sleep(30)
        finally:
            # Like a driver that needs time to close a stuck connection.
            await asyncio.sleep(0.5)

    async def run() -> float:
        started = time.perf_counter()
        await _recorder(_FakeRepository(hang), 0.05).record(LlmCallStatus.OK, _result())
        return time.perf_counter() - started

    assert asyncio.run(run()) < 0.3
