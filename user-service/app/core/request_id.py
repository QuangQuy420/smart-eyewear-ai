"""Request id (`X-Request-Id`) and logging setup: one id per request, printed on every log line.

Contract: `infra/contracts/README.md`. An incoming id matching `^[A-Za-z0-9-]{8,64}$` is kept,
anything else is replaced by a new UUID, and the id is returned on the response.

The middleware is pure ASGI (not `BaseHTTPMiddleware`), so the context variable it sets is the one
that endpoints and exception handlers see. It is never reset: each request runs in its own context.
"""
import logging
import re
import time
import uuid
from contextvars import ContextVar
from urllib.parse import quote

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-Id"
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,64}")

# "-" is printed outside a request (startup, shutdown).
_request_id: ContextVar[str] = ContextVar("request_id", default="-")

access_logger = logging.getLogger("app.access")


class _RequestIdFilter(logging.Filter):
    """Makes `%(request_id)s` available to the log format."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get()
        return True


_request_id_filter = _RequestIdFilter()


def configure_logging(level: str) -> None:
    """`level` applies to the `app` loggers only: at DEBUG, SQLAlchemy would log query parameters,
    password hashes included."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s",
    )
    logging.getLogger("app").setLevel(level)
    for handler in logging.getLogger().handlers:
        handler.addFilter(_request_id_filter)


class RequestIdMiddleware:
    """Sets the request id, returns it on the response and logs `METHOD /path STATUS <ms>ms`."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        request_id = incoming if _VALID_REQUEST_ID.fullmatch(incoming) else str(uuid.uuid4())
        _request_id.set(request_id)

        # Stays 500 when the app raises before it starts a response.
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
                # The path is percent-decoded: quoted again, `%0a` cannot forge a log line.
                quote(scope["path"]),
                status_code,
                (time.perf_counter() - started) * 1000,
            )
