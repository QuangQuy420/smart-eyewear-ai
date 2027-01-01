"""Tests for `app/core/i18n.py` — the two catalogs match, and the texts of one request follow
its `Accept-Language` header.
"""
import os
from string import Formatter

import pytest
from fastapi.testclient import TestClient

from app.core.i18n import MESSAGES, parse_accept_language
from app.main import app

client = TestClient(app)


def _placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_english_and_vietnamese_have_the_same_keys_and_placeholders() -> None:
    english, vietnamese = MESSAGES["en"], MESSAGES["vi"]

    assert english.keys() == vietnamese.keys()
    for key in english:
        assert _placeholders(english[key]) == _placeholders(vietnamese[key]), key


@pytest.mark.parametrize(
    ("header", "language"),
    [
        ("vi", "vi"),
        ("vi-VN,vi;q=0.9,en;q=0.8", "vi"),
        ("VI;q=0.5", "vi"),
        ("en-US,vi;q=0.9", "en"),
        ("fr", "en"),
        ("vietnamese", "en"),
        ("", "en"),
        (None, "en"),
    ],
)
def test_parse_accept_language_uses_the_first_tag(header, language) -> None:
    assert parse_accept_language(header) == language


@pytest.mark.parametrize(
    ("language", "message", "detail"),
    [
        ("en", "The data is not valid.", "Must be a date in the format YYYY-MM-DD."),
        ("vi", "Dữ liệu không hợp lệ.", "Phải là ngày theo định dạng YYYY-MM-DD."),
    ],
)
def test_validation_details_follow_the_request_language(language, message, detail) -> None:
    response = client.get(
        "/admin/analytics/face-shapes",
        params={"from": "not-a-date"},
        headers={"X-Internal-Key": os.environ["INTERNAL_API_KEY"], "Accept-Language": language},
    )

    body = response.json()
    assert response.status_code == 400
    assert body["message"] == message
    assert body["error"] == {
        "code": "VALIDATION_FAILED",
        "details": [{"field": "from", "message": detail}],
    }


def test_unknown_route_has_a_localized_message() -> None:
    assert client.get("/nope").json()["message"] == "The resource was not found."
    response = client.get("/nope", headers={"Accept-Language": "vi"})
    assert response.json()["message"] == "Không tìm thấy tài nguyên."
