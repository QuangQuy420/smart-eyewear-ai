"""Validation rules for request fields.

A broken rule raises an error of type `RULE_ERROR` that names only the rule. The handler in
`app/main.py` looks up the text `validation.<field>.<rule>`. Any other pydantic error (wrong JSON
type, bad UUID or date) means that the body cannot be read, and gives `BAD_REQUEST`.
"""
import re
import unicodedata
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator
from pydantic_core import PydanticCustomError

RULE_ERROR = "rule"
REQUIRED = "required"

# A dot-separated local part and domain. No top-level domain is needed ("me@localhost" is valid).
_EMAIL = re.compile(
    r"[\w!#$%&'*+/=?^`{|}~-]+(?:\.[\w!#$%&'*+/=?^`{|}~-]+)*"
    r"@[^\W_](?:[\w-]*[^\W_])?(?:\.[^\W_](?:[\w-]*[^\W_])?)*"
)
_USERNAME = re.compile(r"[a-zA-Z0-9_]+")
_PHONE = re.compile(r"0[0-9]{9}")
_PASSWORD = re.compile(r"(?=.*[A-Za-z])(?=.*[0-9]).+")


def broken_rule(rule: str) -> PydanticCustomError:
    return PydanticCustomError(RULE_ERROR, "{rule}", {"rule": rule})


def _utf16_length(value: str) -> int:
    """Length as JavaScript counts it in the web forms (an emoji is 2). For passwords it also keeps
    24 characters within the 72 bytes that bcrypt reads."""
    return len(value.encode("utf-16-le")) // 2


def _is_person_name(value: str) -> bool:
    return all(char in " .'-" or unicodedata.category(char).startswith("L") for char in value)


def _text(
    *,
    required: bool = False,
    min_length: int = 0,
    max_length: int | None = None,
    matches: Callable[[str], Any] | None = None,
) -> AfterValidator:
    """Checks the rules in this order and reports the first broken one."""

    def check(value: str) -> str:
        if "\x00" in value:
            raise ValueError("PostgreSQL text cannot contain NUL")
        if required and not value.strip():
            raise broken_rule(REQUIRED)
        length = _utf16_length(value)
        if length < min_length or (max_length is not None and length > max_length):
            raise broken_rule("length" if min_length else "maxLength")
        if matches is not None and not matches(value):
            raise broken_rule("format")
        return value

    return AfterValidator(check)


def _in_the_past(value: date | None) -> date | None:
    if value is not None and value >= datetime.now(UTC).date():
        raise broken_rule("past")
    return value


Email = Annotated[str, _text(required=True, max_length=50, matches=_EMAIL.fullmatch)]
Username = Annotated[
    str, _text(required=True, min_length=4, max_length=30, matches=_USERNAME.fullmatch)
]
LoginIdentifier = Annotated[str, _text(required=True, max_length=50)]
# For a password that was chosen before: only the limits that protect bcrypt.
ExistingPassword = Annotated[str, _text(required=True, max_length=24)]
NewPassword = Annotated[
    str, _text(required=True, min_length=8, max_length=24, matches=_PASSWORD.fullmatch)
]
ResetToken = Annotated[str, _text(required=True)]
FullName = Annotated[str, _text(required=True, min_length=2, max_length=50, matches=_is_person_name)]
# On a profile update a blank name means "keep the current one".
FullNameUpdate = Annotated[str, _text(min_length=2, max_length=50, matches=_is_person_name)]
OptionalPhone = Annotated[str, _text(matches=lambda value: not value or _PHONE.fullmatch(value))]
AvatarUrl = Annotated[str, _text(max_length=500)]
OptionalAddress = Annotated[str, _text(max_length=255)]
BirthDate = Annotated[
    date | None, BeforeValidator(lambda value: value or None), AfterValidator(_in_the_past)
]
ReceiverName = Annotated[str, _text(required=True, min_length=2, max_length=100)]
ReceiverPhone = Annotated[str, _text(required=True, matches=_PHONE.fullmatch)]
StreetAddress = Annotated[str, _text(required=True, max_length=255)]
RoleName = Annotated[str, _text(required=True, min_length=2, max_length=50)]
Description = Annotated[str, _text(max_length=255)]
# A missing flag, null and "" all mean false.
Flag = Annotated[bool, BeforeValidator(lambda value: False if value in (None, "") else value)]
