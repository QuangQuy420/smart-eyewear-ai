"""Stored form of notes and saga log texts.

Background jobs write these texts when no user language is known, so a `Message` is stored as
`i18n:{"key": ..., "params": ...}` and turned into text when it is read. Text without the prefix
was typed by a person, or came from another service without a code, and is returned unchanged.
"""
import json
import logging
from string import Formatter
from typing import Any

from app.core.i18n import DEFAULT_LANGUAGE, MESSAGES, Language, Message

logger = logging.getLogger(__name__)

_PREFIX = "i18n:"
# Length of the VARCHAR columns that hold this text.
MAX_STORED_LENGTH = 1000
# About this many stock shortages fit into one column.
_MAX_LIST_ITEMS = 12
_MIN_CUT_LENGTH = 20


def to_stored(note: Message | str | None) -> str | None:
    """Text for a VARCHAR(1000) column. A message that is too long loses details (list items, then
    the end of long parameters), so the stored JSON is always complete."""
    if note is None:
        return None
    if isinstance(note, str):
        return note[:MAX_STORED_LENGTH]
    data = _to_json(note)
    stored = _dump(data)
    while len(stored) > MAX_STORED_LENGTH:
        if not _shorten(data):
            return note.text(DEFAULT_LANGUAGE)[:MAX_STORED_LENGTH]
        stored = _dump(data)
    return stored


def render_stored(text: str | None, language: Language | None = None) -> str | None:
    """The stored text in `language` (default: the language of the current request). Anything that
    cannot be translated is returned as it is stored."""
    if text is None or not text.startswith(_PREFIX):
        return text
    try:
        return _from_json(json.loads(text[len(_PREFIX) :])).text(language)
    except Exception:
        return text


def event_reason(
    reason: str | None, code: str | None, params: Any, default_key: str
) -> Message | str:
    """Why another service refused a saga step: a translatable message when the event has a known
    code with usable parameters, else its plain text, else `default_key`."""
    template = MESSAGES[DEFAULT_LANGUAGE].get(f"reason.{code}") if code else None
    if template is not None:
        try:
            names = [name for _, name, _, _ in Formatter().parse(template) if name]
            message = Message(f"reason.{code}", {name: params[name] for name in names})
            message.text()
            return message
        except Exception:
            # The other service sent parameters of another shape: use its plain text.
            logger.warning("Cannot use the parameters of reason %s: %r", code, params)
    return reason or Message(default_key)


def _to_json(message: Message) -> dict[str, Any]:
    return {
        "key": message.key,
        "params": {
            name: _to_json(value) if isinstance(value, Message) else _copy(value)
            for name, value in message.params.items()
        },
    }


def _from_json(data: dict[str, Any]) -> Message:
    return Message(
        data["key"],
        {
            name: _from_json(value) if isinstance(value, dict) and "key" in value else value
            for name, value in (data.get("params") or {}).items()
        },
    )


def _copy(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


def _dump(data: dict[str, Any]) -> str:
    return _PREFIX + json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _shorten(message: dict[str, Any]) -> bool:
    """Drop one detail of `message` in place. False when nothing is left to drop."""
    params = message["params"]
    for value in params.values():
        if isinstance(value, dict) and "key" in value and _shorten(value):
            return True
    items = params.get("items")
    if isinstance(items, list) and len(items) > 1:
        kept = min(len(items) - 1, _MAX_LIST_ITEMS)
        params["more"] = params.get("more", 0) + len(items) - kept
        del items[kept:]
        return True
    name = max(
        (name for name, value in params.items() if isinstance(value, str)),
        key=lambda name: len(params[name]),
        default=None,
    )
    if name is None or len(params[name]) <= _MIN_CUT_LENGTH:
        return False
    params[name] = params[name][: len(params[name]) * 3 // 4].rstrip("…") + "…"
    return True
