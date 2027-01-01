"""Domain errors. Each one knows its HTTP status, `error.code` and a message key that is turned
into text in the language of the request."""
from typing import Any

from app.core.i18n import DEFAULT_LANGUAGE, Message


class AppError(Exception):
    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(self, key: str, details: Any = None, **params: Any) -> None:
        self.message = Message(key, params)
        self.details = details
        # English, for logs.
        super().__init__(self.message.text(DEFAULT_LANGUAGE))


class BadRequestError(AppError):
    status_code = 400
    code = "BAD_REQUEST"


class ValidationFailedError(AppError):
    status_code = 400
    code = "VALIDATION_FAILED"


class InvalidInternalKeyError(AppError):
    status_code = 403
    code = "INVALID_INTERNAL_KEY"


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"


class CartChangedError(AppError):
    """A selected cart item no longer has the price or availability the user saw."""

    status_code = 409
    code = "CART_CHANGED"


class ExternalServiceError(AppError):
    status_code = 502
    code = "EXTERNAL_SERVICE_ERROR"
