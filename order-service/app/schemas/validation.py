"""Turns pydantic errors into the localized `error.details` of a 400."""
from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import AfterValidator
from pydantic_core import PydanticCustomError

from app.core.i18n import DEFAULT_LANGUAGE, MESSAGES, translate

# Pydantic error type -> last part of the catalog key `validation.<field>.<problem>`.
_PROBLEMS = {
    "missing": "required",
    "blank": "required",
    "too_short": "required",
    "string_too_long": "max",
    "less_than_equal": "max",
    "greater_than_equal": "min",
    "string_pattern_mismatch": "pattern",
}


def _reject_blank(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("blank", "Must not be blank")
    return value


NotBlank = AfterValidator(_reject_blank)


def body_error_details(errors: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """First problem of each field: `{field: text}`."""
    details: dict[str, str] = {}
    for error in errors:
        location = [str(part) for part in error["loc"] if part != "body"]
        if location:
            details.setdefault(".".join(location), _text(location[0], error))
    return details


def _text(field: str, error: Mapping[str, Any]) -> str:
    # An explicit null means the same as a missing field.
    problem = "required" if error.get("input") is None else _PROBLEMS.get(error["type"])
    key = f"validation.{field}.{problem}"
    return translate(key if key in MESSAGES[DEFAULT_LANGUAGE] else "validation.invalid")
