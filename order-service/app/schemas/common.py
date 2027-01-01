"""Shared response envelope and field types (`infra/contracts/README.md`)."""
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Generic, Self, TypeVar

from pydantic import BaseModel, ConfigDict, PlainSerializer
from pydantic.alias_generators import to_camel

from app.core.clock import to_local
from app.core.i18n import translate

T = TypeVar("T")


class CamelModel(BaseModel):
    """camelCase in JSON, snake_case in Python."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def to_json_number(value: Decimal) -> int | float:
    """JSON number for an amount. Clients do arithmetic on it, so it must not be a string."""
    return int(value) if value == value.to_integral_value() else float(value)


# Decimal in Python, number in JSON.
Money = Annotated[Decimal, PlainSerializer(to_json_number, when_used="json")]
# Aware datetime in Python, Vietnam local time without an offset in JSON.
LocalDateTime = Annotated[
    datetime, PlainSerializer(lambda value: to_local(value).isoformat(), return_type=str)
]


class ApiResponse(BaseModel, Generic[T]):
    success: bool = True
    message: str
    data: T

    @classmethod
    def ok(cls, data: T) -> Self:
        return cls(message=translate("success"), data=data)


class PageMeta(CamelModel):
    page: int
    limit: int
    total: int
    total_pages: int


class PageResponse(BaseModel, Generic[T]):
    success: bool = True
    message: str
    data: list[T]
    meta: PageMeta

    @classmethod
    def of(cls, items: list[T], total: int, page: "PageParams") -> Self:
        return cls(
            message=translate("success"),
            data=items,
            meta=PageMeta(
                page=page.page,
                limit=page.limit,
                total=total,
                total_pages=-(-total // page.limit),
            ),
        )


class PageParams(BaseModel):
    """A valid page request; `page` starts at 1."""

    page: int
    limit: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.limit


def error_body(message: str, code: str, details: Any = None) -> dict[str, Any]:
    return {"success": False, "message": message, "error": {"code": code, "details": details}}
