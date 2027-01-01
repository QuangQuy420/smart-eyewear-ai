"""Request id, request language and logging setup.

`X-Request-Id` (rules: `infra/contracts/README.md`) is kept when it is valid, otherwise replaced.
It is echoed on the response, printed on every log line and forwarded on outgoing calls. The
language comes from `Accept-Language`.

The middleware is pure ASGI (not `BaseHTTPMiddleware`) so that the endpoint and the exception
handlers see the context variables it sets.
"""
import logging
import re
import time
import uuid
from contextvars import ContextVar
from urllib.parse import quote

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.i18n import language_var, parse_accept_language

REQUEST_ID_HEADER = "X-Request-Id"
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,64}")
# Startup, RabbitMQ consumers and background jobs.
_NO_REQUEST_ID = "-"

request_id_var: ContextVar[str] = ContextVar("request_id", default=_NO_REQUEST_ID)

access_logger = logging.getLogger("app.access")


def outgoing_headers() -> dict[str, str]:
    """Headers for a call to another service: the language and id of the current request."""
    headers = {"Accept-Language": language_var.get()}
    if request_id_var.get() != _NO_REQUEST_ID:
        headers[REQUEST_ID_HEADER] = request_id_var.get()
    return headers


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


_request_id_filter = _RequestIdFilter()


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for handler in logging.getLogger().handlers:
        handler.addFilter(_request_id_filter)


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        request_id = headers.get(REQUEST_ID_HEADER, "")
        if not _VALID_REQUEST_ID.fullmatch(request_id):
            request_id = str(uuid.uuid4())
        request_id_var.set(request_id)
        language_var.set(parse_accept_language(headers.get("Accept-Language")))

        # Stays 500 when the app breaks off without a response.
        status_code = 500
        started = time.perf_counter()

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            access_logger.info(
                "%s %s %s %.1fms",
                scope["method"],
                # The path is percent-decoded: quoted again, or `%0a` would forge a log line.
                quote(scope["path"]),
                status_code,
                (time.perf_counter() - started) * 1000,
            )
