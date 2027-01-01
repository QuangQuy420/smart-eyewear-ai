"""Response envelope (`infra/contracts/README.md`) and the base classes of the schemas."""
import math
from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, model_serializer
from pydantic.alias_generators import to_camel

T = TypeVar("T")


class RequestModel(BaseModel):
    """Camel-case JSON in, unknown fields ignored, numbers accepted for text."""

    model_config = ConfigDict(alias_generator=to_camel, coerce_numbers_to_str=True)


class ResponseModel(BaseModel):
    """Camel-case JSON out; can be built straight from an ORM object."""

    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, from_attributes=True
    )


class PageMeta(ResponseModel):
    page: int
    limit: int
    total: int
    total_pages: int


class ApiResponse(BaseModel, Generic[T]):
    success: bool = True
    message: str
    data: T
    meta: PageMeta | None = None

    @model_serializer(mode="wrap")
    def _omit_empty_meta(self, handler):
        body = handler(self)
        if body.get("meta") is None:
            body.pop("meta", None)
        return body


def ok(message: str, data: T = None) -> ApiResponse[T]:
    return ApiResponse(message=message, data=data)


def paginated(
    message: str, items: Sequence[T], *, total: int, page: int, limit: int
) -> ApiResponse[list[T]]:
    return ApiResponse(
        message=message,
        data=list(items),
        meta=PageMeta(
            page=page, limit=limit, total=total, total_pages=math.ceil(total / limit)
        ),
    )


def error_body(message: str, code: str, details: Any = None) -> dict[str, Any]:
    return {
        "success": False,
        "message": message,
        "data": None,
        "error": {"code": code, "details": details},
    }
