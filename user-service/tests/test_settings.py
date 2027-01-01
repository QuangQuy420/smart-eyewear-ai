from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.core.config import Settings, parse_duration


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("3600", timedelta(hours=1)),
        ("1d", timedelta(days=1)),
        (" 30m ", timedelta(minutes=30)),
        ("500ms", timedelta(milliseconds=500)),
    ],
)
def test_duration_formats(value: str, expected: timedelta) -> None:
    assert parse_duration(value) == expected


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("JWT_SECRET", " "),
        ("JWT_SECRET", "not base64!"),
        ("JWT_SECRET", "c2hvcnQ="),
        ("INTERNAL_API_KEY", ""),
        ("JWT_EXPIRES_IN", "1 week"),
    ],
)
def test_bad_setting_stops_startup_without_printing_it(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)
    assert name in str(error.value)
    assert "input_value" not in str(error.value)
