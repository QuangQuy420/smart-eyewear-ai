import pytest

from app.core.errors import ErrorCode
from app.core.i18n import MESSAGES, parse_language


def test_both_languages_have_the_same_keys() -> None:
    assert MESSAGES["en"].keys() == MESSAGES["vi"].keys()


def test_every_error_code_has_a_message() -> None:
    assert {f"error.{code}" for code in ErrorCode} <= MESSAGES["en"].keys()


@pytest.mark.parametrize(
    ("header", "language"),
    [
        (None, "en"),
        ("", "en"),
        ("vi", "vi"),
        ("vi-VN,vi;q=0.9,en;q=0.8", "vi"),
        ("VI;q=0.5", "vi"),
        ("en-US,vi;q=0.9", "en"),
        ("vietnamese", "en"),
        ("*", "en"),
    ],
)
def test_language_comes_from_the_first_tag(header: str | None, language: str) -> None:
    assert parse_language(header) == language
