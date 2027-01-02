"""Saves the usage and cost of each Gemini call in `llm_calls` — best effort.

A lost row is acceptable, a lost answer is not: `record` never raises and takes at most
`RECORD_TIMEOUT_SECONDS`, also when the database is down or hangs.
"""
import asyncio
import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from decimal import Decimal
from functools import lru_cache
from typing import Protocol

from app.core.config import Settings, get_settings
from app.core.request_id import current_request_id
from app.db.models import LlmCallStatus
from app.repositories.gemini_client import (
    GeminiResult,
    LlmError,
    LlmHttpStatusError,
    LlmTimeoutError,
    LlmUnavailableError,
)
from app.repositories.llm_call_repository import ILlmCallRepository, llm_call_repository_scope

logger = logging.getLogger(__name__)

RECORD_TIMEOUT_SECONDS = 1.0
_TOKENS_PER_PRICE_UNIT = 1_000_000

LlmCallScope = Callable[[], AbstractAsyncContextManager[ILlmCallRepository]]


class ILlmCallRecorder(Protocol):
    async def record(self, status: LlmCallStatus, result: GeminiResult) -> None:
        """Save one call. Never raises because of the save."""


class LlmCallRecorder:
    """Database-backed `ILlmCallRecorder`."""

    def __init__(
        self,
        settings: Settings,
        *,
        scope: LlmCallScope = llm_call_repository_scope,
        timeout_seconds: float = RECORD_TIMEOUT_SECONDS,
    ) -> None:
        self._settings = settings
        self._scope = scope
        self._timeout_seconds = timeout_seconds
        # The event loop keeps only weak references to tasks; a cancelled save may still need
        # some time to close its connection.
        self._tasks: set[asyncio.Task[None]] = set()

    async def record(self, status: LlmCallStatus, result: GeminiResult) -> None:
        task = asyncio.create_task(self._save(status, result))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        # Not `asyncio.wait_for`: it waits until the cancelled task has really ended, so a stuck
        # connection would hold the customer's answer longer than the limit.
        done, _ = await asyncio.wait({task}, timeout=self._timeout_seconds)
        if not done:
            task.cancel()
            logger.warning("LLM call not saved within %ss", self._timeout_seconds)

    async def _save(self, status: LlmCallStatus, result: GeminiResult) -> None:
        try:
            cost = call_cost_usd(result, self._settings)
            async with self._scope() as repository:
                await repository.add(status, result, cost, current_request_id())
        except Exception:
            logger.exception("Failed to save the LLM call")


def status_of(error: LlmError) -> LlmCallStatus:
    """The saved status for an error raised by `IGeminiClient.generate`."""
    if isinstance(error, LlmTimeoutError):
        return LlmCallStatus.TIMEOUT
    if isinstance(error, LlmUnavailableError):
        return LlmCallStatus.UNAVAILABLE
    if isinstance(error, LlmHttpStatusError):
        return LlmCallStatus.HTTP_ERROR
    return LlmCallStatus.BAD_ANSWER


def call_cost_usd(result: GeminiResult, settings: Settings) -> Decimal | None:
    """Cost of one call, or `None` when it is not known: a price is missing, or there is no
    prompt count. With a prompt count, another missing count means 0 tokens of that kind."""
    prices = (
        settings.GEMINI_PRICE_INPUT,
        settings.GEMINI_PRICE_CACHED,
        settings.GEMINI_PRICE_OUTPUT,
    )
    if result.prompt_tokens is None or None in prices:
        return None
    input_price, cached_price, output_price = (Decimal(str(price)) for price in prices)
    # `prompt_tokens` includes the cached ones.
    cached = min(result.cached_tokens or 0, result.prompt_tokens)
    # Thinking tokens are billed as output.
    output = (result.thinking_tokens or 0) + (result.output_tokens or 0)
    total = (
        (result.prompt_tokens - cached) * input_price
        + cached * cached_price
        + output * output_price
    )
    return total / _TOKENS_PER_PRICE_UNIT


@lru_cache
def get_llm_call_recorder() -> LlmCallRecorder:
    """FastAPI `Depends` provider — one recorder per process."""
    return LlmCallRecorder(get_settings())
