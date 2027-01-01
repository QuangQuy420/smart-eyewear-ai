"""Turns every error into the shared error envelope (`infra/contracts/README.md`)."""
import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic.alias_generators import to_camel
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import AppError
from app.core.i18n import translate
from app.schemas.common import error_body
from app.schemas.validation import body_error_details

logger = logging.getLogger(__name__)

_CODES = {401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND", 409: "CONFLICT"}


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(StaleDataError, _version_conflict)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(HTTPException, _http_error)


def _response(status: int, message: str, code: str, details: Any = None) -> JSONResponse:
    return JSONResponse(error_body(message, code, details), status_code=status)


async def _app_error(request: Request, exc: AppError) -> JSONResponse:
    return _response(exc.status_code, exc.message.text(), exc.code, exc.details)


async def _version_conflict(request: Request, exc: StaleDataError) -> JSONResponse:
    # A saga reply, a job or an admin changed the order while this request was working on it.
    return _response(409, translate("order.justUpdated"), "CONFLICT")


async def _invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    if any(error["type"] == "json_invalid" or error["loc"] == ("body",) for error in errors):
        # No JSON object at all.
        return _response(400, translate("http.badRequest"), "BAD_REQUEST")
    for error in errors:
        source, name = error["loc"][0], str(error["loc"][-1])
        if source == "path":
            name = to_camel(name)
        if source == "header" and error["type"] == "missing":
            return _response(
                400, translate("validation.missingHeader", name=name), "BAD_REQUEST"
            )
        if source != "body":
            return _response(
                400,
                translate("validation.parameter", name=name),
                "VALIDATION_FAILED",
                {name: translate("validation.invalid")},
            )
    return _response(
        400, translate("validation.failed"), "VALIDATION_FAILED", body_error_details(errors)
    )


async def _http_error(request: Request, exc: HTTPException) -> JSONResponse:
    """Unknown path, wrong method and the like."""
    key = "http.notFound" if exc.status_code == 404 else "http.badRequest"
    return _response(exc.status_code, translate(key), _CODES.get(exc.status_code, "BAD_REQUEST"))


class UnexpectedErrorMiddleware:
    """Answers every other error with a 500. Not an exception handler for `Exception`: Starlette
    raises the error again after calling that one, and uvicorn then closes the connection, which
    breaks the next request of a client that keeps connections open, like api-gateway."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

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
            logger.exception("Unhandled error")
            response = _response(500, translate("http.internalError"), "INTERNAL_ERROR")
            await response(scope, receive, send)
