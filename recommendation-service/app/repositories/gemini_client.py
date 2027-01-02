"""REST client to the Gemini API (`models.generateContent`) — interface + `httpx`-backed
implementation, modelled on `product_client.py`.

One non-streaming call per chat message:
`POST {GEMINI_BASE_URL}/models/{GEMINI_MODEL}:generateContent` with the API key in the
`x-goog-api-key` header (never in the URL, so it cannot end up in logs), a system instruction, the
conversation as `contents` (roles `user` / `model`), JSON output that follows the caller's JSON
Schema, and an output limit (`GEMINI_MAX_OUTPUT_TOKENS`). Returns a `GeminiResult`: the model's
raw text (the caller parses it) with the token counts, finish reason and latency of the call.
An answer that reaches the limit is cut in the middle of the JSON, so it is an error.
Usage is logged for every answer that has it, before the text is checked, so an answer that is
blocked or cut off is counted too. The log never has chat text.

External call: it does NOT carry `X-Request-Id` and sends no user id / profile data — only
the system instruction and the chat text. Every failure becomes a typed error so the router
can answer 503 / 504 / 502 instead of an unhandled 500.
"""
import logging
import time
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.i18n import LocalizedError

logger = logging.getLogger(__name__)

GEMINI_ROLE_USER = "user"
GEMINI_ROLE_MODEL = "model"
_FINISH_MAX_TOKENS = "MAX_TOKENS"


@dataclass(frozen=True)
class GeminiResult:
    """One Gemini call. A count that Gemini did not send is `None`, not 0. On a failed call
    `text` is empty and only the fields known at that point are set."""

    model: str
    latency_ms: int
    text: str = ""
    prompt_tokens: int | None = None
    # Part of `prompt_tokens` that was read from Gemini's cache (billed at a lower price).
    cached_tokens: int | None = None
    # Not part of `output_tokens`, but billed at the output price.
    thinking_tokens: int | None = None
    output_tokens: int | None = None
    finish_reason: str | None = None


class LlmError(LocalizedError):
    """Base class for errors raised when talking to the Gemini API. `result` is set when the
    call was sent (it stays `None` when the chat is not configured)."""

    def __init__(self, key: str, *, result: GeminiResult | None = None, **params: Any) -> None:
        super().__init__(key, **params)
        self.result = result


class LlmNotConfiguredError(LlmError):
    """`GEMINI_API_KEY` or `GEMINI_MODEL` is empty — chat is disabled."""


class LlmTimeoutError(LlmError):
    """Gemini did not answer within `GEMINI_TIMEOUT_SECONDS`."""


class LlmUnavailableError(LlmError):
    """Gemini is unreachable (network error) or rejected the call with 429 (quota)."""


class LlmBadResponseError(LlmError):
    """Gemini answered with a body without usable text, or the answer was cut off."""


class LlmHttpStatusError(LlmBadResponseError):
    """Gemini answered with an error status other than 429 (e.g. 400, 401, 500)."""


class IGeminiClient(Protocol):
    @property
    def is_configured(self) -> bool:
        """True when both the API key and the model name are set."""

    async def generate(
        self,
        system_instruction: str,
        contents: list[tuple[str, str]],
        answer_schema: dict[str, Any],
    ) -> GeminiResult:
        """The model's JSON answer for `contents` (`(role, text)` pairs, role `user` / `model`,
        oldest first), in the shape of `answer_schema` (JSON Schema). Raises
        `LlmNotConfiguredError`, `LlmTimeoutError`, `LlmUnavailableError` or
        `LlmBadResponseError`."""


class HttpxGeminiClient:
    """`httpx`-backed `IGeminiClient`."""

    def __init__(self, settings: Settings) -> None:
        # Stripped so whitespace-only values count as "not configured"; AI Studio lists models
        # as `models/<name>`, which would otherwise build `/models/models/...`.
        self._api_key = settings.GEMINI_API_KEY.strip()
        self._model = settings.GEMINI_MODEL.strip().removeprefix("models/")
        self._base_url = settings.GEMINI_BASE_URL
        self._timeout = settings.GEMINI_TIMEOUT_SECONDS
        self._max_output_tokens = settings.GEMINI_MAX_OUTPUT_TOKENS

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self._model)

    async def generate(
        self,
        system_instruction: str,
        contents: list[tuple[str, str]],
        answer_schema: dict[str, Any],
    ) -> GeminiResult:
        if not self.is_configured:
            raise LlmNotConfiguredError("ai.not_configured")

        body = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": role, "parts": [{"text": text}]} for role, text in contents],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": answer_schema,
                "maxOutputTokens": self._max_output_tokens,
            },
        }
        started = time.perf_counter()

        def call_info() -> GeminiResult:
            return GeminiResult(
                model=self._model, latency_ms=round((time.perf_counter() - started) * 1000)
            )

        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout,
                headers={"x-goog-api-key": self._api_key},
            ) as client:
                response = await client.post(f"/models/{self._model}:generateContent", json=body)
        except httpx.TimeoutException as exc:
            logger.warning("Gemini API timed out after %ss", self._timeout)
            raise LlmTimeoutError("ai.timeout", result=call_info()) from exc
        except httpx.HTTPError as exc:
            logger.warning("Gemini API unreachable: %s", type(exc).__name__)
            raise LlmUnavailableError("ai.unreachable", result=call_info()) from exc

        result = call_info()
        if response.status_code == 429:
            logger.warning("Gemini API rate limit / quota reached (429)")
            raise LlmUnavailableError("ai.overloaded", result=result)
        if response.status_code != 200:
            logger.warning(
                "Gemini API returned %d: %s", response.status_code, _error_message(response)
            )
            raise LlmHttpStatusError(
                "ai.error_status", result=result, status=response.status_code
            )

        try:
            body = response.json()
            result = _with_usage(result, body)
            _log_usage(result)
            if result.finish_reason == _FINISH_MAX_TOKENS:
                logger.warning(
                    "Gemini answer was cut off at GEMINI_MAX_OUTPUT_TOKENS=%d",
                    self._max_output_tokens,
                )
                raise LlmBadResponseError("ai.invalid_response", result=result)
            return replace(result, text=_candidate_text(body))
        except (
            ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError
        ) as exc:
            # Only the type: the text of a decode error has the whole body, so also the chat text.
            logger.warning(
                "Gemini API returned an unexpected body: %s (finish=%s)",
                type(exc).__name__,
                result.finish_reason,
            )
            raise LlmBadResponseError("ai.invalid_response", result=result) from exc


def _with_usage(result: GeminiResult, body: Any) -> GeminiResult:
    """`result` with the token counts and the finish reason of `body`. Never raises: a missing
    or malformed field stays `None`."""
    if not isinstance(body, dict):
        return result
    usage = body.get("usageMetadata")
    usage = usage if isinstance(usage, dict) else {}

    def count(name: str) -> int | None:
        value = usage.get(name)
        return value if type(value) is int and value >= 0 else None

    candidates = body.get("candidates")
    first = candidates[0] if isinstance(candidates, list) and candidates else None
    finish_reason = first.get("finishReason") if isinstance(first, dict) else None
    return replace(
        result,
        prompt_tokens=count("promptTokenCount"),
        cached_tokens=count("cachedContentTokenCount"),
        thinking_tokens=count("thoughtsTokenCount"),
        output_tokens=count("candidatesTokenCount"),
        finish_reason=finish_reason if isinstance(finish_reason, str) else None,
    )


def _log_usage(result: GeminiResult) -> None:
    logger.info(
        "Gemini usage: model=%s prompt=%s cached=%s thinking=%s output=%s latency_ms=%d finish=%s",
        result.model,
        result.prompt_tokens,
        result.cached_tokens,
        result.thinking_tokens,
        result.output_tokens,
        result.latency_ms,
        result.finish_reason,
    )


def _candidate_text(body: dict[str, Any]) -> str:
    """Joined text parts of the first candidate (thought parts skipped). Raises `ValueError`
    when there is no text (e.g. the prompt or the answer was blocked)."""
    parts = body["candidates"][0]["content"]["parts"]
    text = "".join(
        part["text"]
        for part in parts
        if isinstance(part.get("text"), str) and not part.get("thought")
    )
    if not text.strip():
        raise ValueError(
            f"no text in candidate (finishReason={body['candidates'][0].get('finishReason')})"
        )
    return text


def _error_message(response: httpx.Response) -> str:
    """Google's `error.message` for logs (short), or the status text."""
    try:
        return str(response.json()["error"]["message"])[:200]
    except (ValueError, KeyError, TypeError):
        return response.reason_phrase


@lru_cache
def get_gemini_client() -> HttpxGeminiClient:
    """FastAPI `Depends` provider — single shared client instance per process."""
    return HttpxGeminiClient(get_settings())
