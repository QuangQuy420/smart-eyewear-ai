"""Unit tests for `HttpxGeminiClient.generate`: the usage data of each call and the error per
failure. `httpx.MockTransport` replaces the network, so the real Gemini API is never called."""
import asyncio
import json
import logging
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.repositories.gemini_client import (
    GeminiResult,
    HttpxGeminiClient,
    LlmBadResponseError,
    LlmError,
    LlmHttpStatusError,
    LlmTimeoutError,
    LlmUnavailableError,
)

_KEY = "secret-test-key"
_QUESTION = "private question of the customer"
_ANSWER = '{"reply": "private answer of the model", "skus": []}'
_SCHEMA = {"type": "object", "properties": {"reply": {"type": "string"}}}
_SETTINGS = Settings(
    GEMINI_API_KEY=_KEY, GEMINI_MODEL="models/test-model", GEMINI_MAX_OUTPUT_TOKENS=300
)
_USAGE = {
    "promptTokenCount": 4000,
    "cachedContentTokenCount": 1000,
    "thoughtsTokenCount": 50,
    "candidatesTokenCount": 120,
    "totalTokenCount": 4170,
}


def _body(text: str | None = _ANSWER, finish: str = "STOP", usage: Any = _USAGE) -> dict[str, Any]:
    content = {"parts": [{"text": text}]} if text is not None else {}
    body: dict[str, Any] = {"candidates": [{"content": content, "finishReason": finish}]}
    if usage is not None:
        body["usageMetadata"] = usage
    return body


def _generate(monkeypatch: pytest.MonkeyPatch, handler) -> GeminiResult:
    real_async_client = httpx.AsyncClient

    class _PatchedAsyncClient(real_async_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr("app.repositories.gemini_client.httpx.AsyncClient", _PatchedAsyncClient)
    return asyncio.run(
        HttpxGeminiClient(_SETTINGS).generate("system", [("user", _QUESTION)], _SCHEMA)
    )


def _error(monkeypatch: pytest.MonkeyPatch, handler) -> LlmError:
    with pytest.raises(LlmError) as caught:
        _generate(monkeypatch, handler)
    return caught.value


def test_a_good_answer_carries_text_and_usage(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=_body())

    with caplog.at_level(logging.INFO):
        result = _generate(monkeypatch, handler)

    assert result.text == _ANSWER
    assert result.model == "test-model"
    assert (result.prompt_tokens, result.cached_tokens) == (4000, 1000)
    assert (result.thinking_tokens, result.output_tokens) == (50, 120)
    assert result.finish_reason == "STOP"
    assert result.latency_ms >= 0
    sent = json.loads(requests[0].content)
    assert sent["contents"][0]["parts"][0]["text"] == _QUESTION
    assert sent["generationConfig"] == {
        "responseMimeType": "application/json",
        "responseJsonSchema": _SCHEMA,
        "maxOutputTokens": 300,
    }
    # The log has the numbers, but no chat text and no key.
    assert "model=test-model prompt=4000 cached=1000 thinking=50 output=120" in caplog.text
    assert "finish=STOP" in caplog.text
    for private in (_KEY, "private question", "private answer"):
        assert private not in caplog.text


@pytest.mark.parametrize("usage", [None, {}, "broken", {"promptTokenCount": "4000"}])
def test_missing_usage_is_none_and_not_zero(monkeypatch: pytest.MonkeyPatch, usage: Any) -> None:
    result = _generate(monkeypatch, lambda _: httpx.Response(200, json=_body(usage=usage)))

    assert result.text == _ANSWER
    assert result.prompt_tokens is None
    assert result.cached_tokens is None
    assert result.thinking_tokens is None
    assert result.output_tokens is None


def test_an_answer_without_text_still_logs_and_carries_its_usage(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        error = _error(
            monkeypatch, lambda _: httpx.Response(200, json=_body(text=None, finish="SAFETY"))
        )

    assert type(error) is LlmBadResponseError
    assert error.result is not None
    assert error.result.prompt_tokens == 4000
    assert error.result.finish_reason == "SAFETY"
    assert "prompt=4000" in caplog.text


def test_a_cut_off_answer_is_a_bad_response_and_keeps_its_usage(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    # Even when the cut text can be read: nobody knows what is missing.
    with caplog.at_level(logging.INFO):
        error = _error(
            monkeypatch, lambda _: httpx.Response(200, json=_body(finish="MAX_TOKENS"))
        )

    assert type(error) is LlmBadResponseError
    assert error.result is not None
    assert (error.result.output_tokens, error.result.finish_reason) == (120, "MAX_TOKENS")
    assert "output=120" in caplog.text
    assert "cut off at GEMINI_MAX_OUTPUT_TOKENS=300" in caplog.text
    assert "private answer" not in caplog.text


@pytest.mark.parametrize(
    ("status", "error_type"),
    [(400, LlmHttpStatusError), (401, LlmHttpStatusError), (500, LlmHttpStatusError),
     (429, LlmUnavailableError)],
)
def test_an_error_status_carries_the_model(
    monkeypatch: pytest.MonkeyPatch, status: int, error_type: type[LlmError]
) -> None:
    error = _error(monkeypatch, lambda _: httpx.Response(status, json={}))

    assert type(error) is error_type
    assert error.result is not None
    assert error.result.model == "test-model"
    assert error.result.prompt_tokens is None


@pytest.mark.parametrize(
    ("raised", "error_type"),
    [(httpx.ReadTimeout("slow"), LlmTimeoutError), (httpx.ConnectError("down"), LlmUnavailableError)],
)
def test_a_network_failure_carries_model_and_latency(
    monkeypatch: pytest.MonkeyPatch, raised: httpx.HTTPError, error_type: type[LlmError]
) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        raise raised

    error = _error(monkeypatch, handler)

    assert type(error) is error_type
    assert error.result is not None
    assert error.result.model == "test-model"
    assert error.result.latency_ms >= 0


@pytest.mark.parametrize(
    "content",
    [b"<html>", b"[" * 100_000, b'{"text": "private answer \xff"}'],
    ids=["html", "deep", "not utf-8"],
)
def test_a_body_that_cannot_be_read_is_a_bad_response_and_is_not_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, content: bytes
) -> None:
    error = _error(monkeypatch, lambda _: httpx.Response(200, content=content))

    assert "unexpected body" in caplog.text
    assert "private answer" not in caplog.text

    assert type(error) is LlmBadResponseError
    assert error.result is not None
