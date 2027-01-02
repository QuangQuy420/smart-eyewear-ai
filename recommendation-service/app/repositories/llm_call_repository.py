"""`llm_calls` table access — interface + SQLAlchemy async implementation.

The repository never commits. Writes use `llm_call_repository_scope`, its own unit of work,
because the chat request has no database session. The admin page reads with the request session.
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

from fastapi import Depends
from sqlalchemy import ColumnElement, Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import LlmCall, LlmCallStatus
from app.db.session import get_db_session, get_sessionmaker
from app.repositories.gemini_client import GeminiResult
from app.repositories.interaction_repository import ADMIN_TIMEZONE_NAME

_FINISH_REASON_MAX_LENGTH = 64


@dataclass(frozen=True)
class LlmUsageStats:
    """Aggregates over a set of calls. Token sums skip the calls without that count."""

    calls: int = 0
    failed_calls: int = 0
    # Calls that have a prompt count — the base of the average tokens per call.
    calls_with_tokens: int = 0
    prompt_tokens: int = 0
    cached_tokens: int = 0
    thinking_tokens: int = 0
    output_tokens: int = 0
    # Sum of the known costs; null when no call has one.
    cost_usd: Decimal | None = None
    calls_without_cost: int = 0
    # Over all calls, also the failed ones: those customers waited too.
    p95_latency_ms: float | None = None


class ILlmCallRepository(Protocol):
    async def add(
        self,
        status: LlmCallStatus,
        result: GeminiResult,
        cost_usd: Decimal | None,
        request_id: str | None,
    ) -> None:
        """Stage one row: the numbers of `result`, never its text."""

    async def usage_by_day(
        self, start: datetime, end: datetime
    ) -> list[tuple[date, LlmUsageStats]]:
        """Usage per `Asia/Ho_Chi_Minh` day for `start <= created_at < end`, ordered by day.
        Days without calls are absent."""

    async def usage_total(self, start: datetime, end: datetime) -> LlmUsageStats:
        """Usage of the whole window. Its own query, because a p95 cannot be made from the p95
        of each day."""


class SqlAlchemyLlmCallRepository:
    """`AsyncSession`-backed `ILlmCallRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self,
        status: LlmCallStatus,
        result: GeminiResult,
        cost_usd: Decimal | None,
        request_id: str | None,
    ) -> None:
        finish_reason = result.finish_reason
        self._session.add(
            LlmCall(
                request_id=request_id,
                model=result.model,
                status=status.value,
                finish_reason=finish_reason and finish_reason[:_FINISH_REASON_MAX_LENGTH],
                prompt_tokens=result.prompt_tokens,
                cached_tokens=result.cached_tokens,
                thinking_tokens=result.thinking_tokens,
                output_tokens=result.output_tokens,
                latency_ms=result.latency_ms,
                cost_usd=cost_usd,
            )
        )

    async def usage_by_day(
        self, start: datetime, end: datetime
    ) -> list[tuple[date, LlmUsageStats]]:
        # Wall-clock time in that zone, independent of the DB session's TimeZone setting.
        day = func.date(func.timezone(ADMIN_TIMEZONE_NAME, LlmCall.created_at)).label("day")
        statement = (
            select(day, *_stats_columns())
            .where(LlmCall.created_at >= start, LlmCall.created_at < end)
            .group_by(day)
            .order_by(day)
        )
        result = await self._session.execute(statement)
        return [(row.day, _to_stats(row)) for row in result]

    async def usage_total(self, start: datetime, end: datetime) -> LlmUsageStats:
        statement = select(*_stats_columns()).where(
            LlmCall.created_at >= start, LlmCall.created_at < end
        )
        return _to_stats((await self._session.execute(statement)).one())


def _stats_columns() -> list[ColumnElement[Any]]:
    """One column per `LlmUsageStats` field, with the same name."""

    def token_sum(column: Any) -> ColumnElement[Any]:
        return func.coalesce(func.sum(column), 0).label(column.key)

    return [
        func.count().label("calls"),
        func.count().filter(LlmCall.status != LlmCallStatus.OK.value).label("failed_calls"),
        func.count(LlmCall.prompt_tokens).label("calls_with_tokens"),
        token_sum(LlmCall.prompt_tokens),
        token_sum(LlmCall.cached_tokens),
        token_sum(LlmCall.thinking_tokens),
        token_sum(LlmCall.output_tokens),
        func.sum(LlmCall.cost_usd).label("cost_usd"),
        func.count().filter(LlmCall.cost_usd.is_(None)).label("calls_without_cost"),
        func.percentile_cont(0.95).within_group(LlmCall.latency_ms).label("p95_latency_ms"),
    ]


def _to_stats(row: Row[Any]) -> LlmUsageStats:
    values = dict(row._mapping)
    values.pop("day", None)
    return LlmUsageStats(**values)


def get_llm_call_repository(
    session: AsyncSession = Depends(get_db_session),
) -> ILlmCallRepository:
    """FastAPI `Depends` provider — one repository per request-scoped session (reads only)."""
    return SqlAlchemyLlmCallRepository(session)


@asynccontextmanager
async def llm_call_repository_scope() -> AsyncIterator[ILlmCallRepository]:
    """One session per call, committed on success and rolled back (by the session context) if
    the body raises."""
    async with get_sessionmaker()() as session:
        yield SqlAlchemyLlmCallRepository(session)
        await session.commit()
