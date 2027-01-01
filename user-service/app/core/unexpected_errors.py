"""Answers an unhandled error with the 500 error envelope."""
import logging
from collections.abc import Callable

from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)


class UnexpectedErrorMiddleware:
    """Not an exception handler for `Exception`: Starlette raises the error again after calling that
    one, and uvicorn then closes the connection, which breaks the next request of a client that keeps
    connections open, like api-gateway."""

    def __init__(self, app: ASGIApp, build_response: Callable[[], Response]) -> None:
        self.app = app
        self._build_response = build_response

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def watched_send(message: Message) -> None:
            nonlocal response_started
            response_started = True
            await send(message)

        try:
            await self.app(scope, receive, watched_send)
        except Exception:
            if response_started:
                raise
            logger.exception("Unhandled error on %s %s", scope["method"], scope["path"])
            await self._build_response()(scope, receive, send)
