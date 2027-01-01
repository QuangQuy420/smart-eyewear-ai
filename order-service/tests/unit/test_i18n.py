import json
from string import Formatter

import pytest

from app.core.i18n import MESSAGES, Message, parse_accept_language
from app.core.notes import MAX_STORED_LENGTH, event_reason, render_stored, to_stored


def _placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_both_languages_have_the_same_keys_and_placeholders():
    assert MESSAGES["en"].keys() == MESSAGES["vi"].keys()
    for key, english in MESSAGES["en"].items():
        assert _placeholders(english) == _placeholders(MESSAGES["vi"][key]), key


@pytest.mark.parametrize(
    ("header", "language"),
    [
        ("vi", "vi"),
        ("vi-VN,en;q=0.5", "vi"),
        ("VI;q=0.9", "vi"),
        ("en-US,vi;q=0.9", "en"),
        ("vietnamese", "en"),
        ("", "en"),
        (None, "en"),
    ],
)
def test_language_of_the_first_tag(header, language):
    assert parse_accept_language(header) == language


def test_stored_note_with_nested_reason_is_translated_when_read():
    reason = event_reason("text", "PAYMENT_BELOW_MINIMUM", {"minAmount": 1_000_000}, "reason.x")
    stored = to_stored(Message("saga.paymentFailed", {"reason": reason}))

    assert stored == (
        'i18n:{"key":"saga.paymentFailed","params":{"reason":'
        '{"key":"reason.PAYMENT_BELOW_MINIMUM","params":{"minAmount":1000000}}}}'
    )
    assert render_stored(stored, "en") == (
        "Payment failed: The payment amount is below the minimum (minimum 1,000,000 VND)"
    )
    assert render_stored(stored, "vi") == (
        "Thanh toán thất bại: Số tiền thanh toán dưới hạn mức tối thiểu (tối thiểu 1.000.000 ₫)"
    )


def test_shortage_reason_lists_every_variant():
    items = [
        {"variantId": "a", "requested": 2, "available": 1},
        {"variantId": "b", "requested": 1, "available": 0},
    ]
    stored = to_stored(event_reason("x", "INSUFFICIENT_STOCK", {"items": items}, "reason.x"))

    assert render_stored(stored, "en") == (
        "Not enough stock for variant: a (requested 2, available 1); b (requested 1, available 0)"
    )


@pytest.mark.parametrize(
    ("code", "params"),
    [
        (None, None),
        ("SOMETHING_NEW", {}),
        ("PAYMENT_BELOW_MINIMUM", None),
        ("PAYMENT_BELOW_MINIMUM", {"minAmount": "many"}),
        ("INSUFFICIENT_STOCK", {"items": [{"variantId": "a"}]}),
    ],
)
def test_reason_without_usable_code_keeps_the_plain_text(code, params):
    assert event_reason("Card declined", code, params, "reason.paymentFailed") == "Card declined"


def test_reason_without_code_and_text_uses_the_default():
    default = event_reason(None, None, None, "reason.paymentFailed")
    assert default == Message("reason.paymentFailed")


@pytest.mark.parametrize(
    "text", [None, "", "Đổi ý", "i18n:", "i18n:[1]", 'i18n:{"key":"no.such.key","params":{}}']
)
def test_text_that_is_not_a_known_message_is_returned_unchanged(text):
    assert render_stored(text, "vi") == text


def test_long_list_is_cut_to_a_complete_json():
    items = [
        {"variantId": f"00000000-0000-4000-8000-{n:012d}", "requested": 2, "available": 1}
        for n in range(200)
    ]
    reason = event_reason("x", "INSUFFICIENT_STOCK", {"items": items}, "reason.x")
    stored = to_stored(Message("saga.stockReserveRejected", {"reason": reason}))

    assert len(stored) <= MAX_STORED_LENGTH
    shown = len(json.loads(stored.removeprefix("i18n:"))["params"]["reason"]["params"]["items"])
    assert shown > 5
    assert render_stored(stored, "en").endswith(f"; and {200 - shown} more")
    assert len(items) == 200, "the event itself is not changed"


def test_long_plain_reason_is_cut_to_a_complete_json():
    stored = to_stored(Message("saga.paymentFailed", {"reason": 'Lỗi "thẻ" ' * 300}))

    assert len(stored) <= MAX_STORED_LENGTH
    assert render_stored(stored, "vi").startswith('Thanh toán thất bại: Lỗi "thẻ" Lỗi')


def test_message_that_cannot_be_shortened_falls_back_to_english_text():
    params = {"items": [{"variantId": "a", "requested": [1] * 2000, "available": 1}]}
    stored = to_stored(event_reason("x", "INSUFFICIENT_STOCK", params, "reason.x"))

    assert len(stored) == MAX_STORED_LENGTH
    assert stored.startswith("Not enough stock for variant: a")
