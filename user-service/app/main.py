"""FastAPI entrypoint: middleware, routers and the handlers that build the error envelope."""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.i18n import LanguageMiddleware, t
from app.core.request_id import RequestIdMiddleware, configure_logging
from app.core.unexpected_errors import UnexpectedErrorMiddleware
from app.db.session import get_engine
from app.routers.addresses import router as addresses_router
from app.routers.auth import router as auth_router
from app.routers.internal import router as internal_router
from app.routers.roles import router as roles_router
from app.routers.users import router as users_router
from app.schemas.common import error_body
from app.schemas.rules import REQUIRED, RULE_ERROR

# Also stops the import, and so the startup, when a required setting is missing.
configure_logging(get_settings().LOG_LEVEL)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await get_engine().dispose()


app = FastAPI(
    title="user-service",
    lifespan=lifespan,
    # A redirect would send the client to this service's internal address.
    redirect_slashes=False,
)
# The last one added runs first: the 500 answer needs the language and the request id.
app.add_middleware(
    UnexpectedErrorMiddleware,
    build_response=lambda: _error_response(ErrorCode.INTERNAL_SERVER_ERROR),
)
app.add_middleware(LanguageMiddleware)
app.add_middleware(RequestIdMiddleware)

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(addresses_router)
app.include_router(roles_router)
app.include_router(internal_router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


def _error_response(code: ErrorCode, details: Any = None, status: int | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status or code.status,
        content=error_body(t(f"error.{code}"), code, details),
    )


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return _error_response(exc.code)


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Errors raised by the framework: unknown route, wrong method, body that is not UTF-8."""
    code = {404: ErrorCode.NOT_FOUND, 405: ErrorCode.METHOD_NOT_ALLOWED}.get(
        exc.status_code, ErrorCode.BAD_REQUEST
    )
    return _error_response(code, status=exc.status_code)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """`VALIDATION_FAILED` with `{field: message}`, or `BAD_REQUEST` for a body that has the wrong
    shape (see `app/schemas/rules.py`)."""
    errors = exc.errors()

    bad_params = {error["loc"][1] for error in errors if error["loc"][0] in ("path", "query")}
    if bad_params:
        invalid = t("validation.invalidValue")
        return _error_response(ErrorCode.VALIDATION_FAILED, {name: invalid for name in bad_params})

    details: dict[str, str] = {}
    for error in errors:
        rule = _broken_rule(error)
        if rule is None:
            return _error_response(ErrorCode.BAD_REQUEST)
        field = error["loc"][1]
        details[field] = t(f"validation.{field}.{rule}")
    return _error_response(ErrorCode.VALIDATION_FAILED, details)


def _broken_rule(error: dict[str, Any]) -> str | None:
    if error["type"] == RULE_ERROR:
        return error["ctx"]["rule"]
    is_field = len(error["loc"]) == 2
    if is_field and (error["type"] == "missing" or error["input"] in (None, "")):
        return REQUIRED
    return None
