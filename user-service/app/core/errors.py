"""Error codes of this service and the exception that carries one.

The code is the stable part of an error response (`error.code`); its text is in
`app/core/i18n.py` under `error.<CODE>`.
"""
from enum import StrEnum


class ErrorCode(StrEnum):
    status: int

    def __new__(cls, value: str, status: int) -> "ErrorCode":
        member = str.__new__(cls, value)
        member._value_ = value
        member.status = status
        return member

    BAD_REQUEST = "BAD_REQUEST", 400
    VALIDATION_FAILED = "VALIDATION_FAILED", 400
    CURRENT_PASSWORD_INCORRECT = "CURRENT_PASSWORD_INCORRECT", 400
    NEW_PASSWORD_SAME_AS_CURRENT = "NEW_PASSWORD_SAME_AS_CURRENT", 400
    RESET_TOKEN_INVALID = "RESET_TOKEN_INVALID", 400
    RESET_TOKEN_EXPIRED = "RESET_TOKEN_EXPIRED", 400
    RESET_TOKEN_USED = "RESET_TOKEN_USED", 400

    INVALID_TOKEN = "INVALID_TOKEN", 401
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS", 401

    FORBIDDEN = "FORBIDDEN", 403
    INVALID_INTERNAL_KEY = "INVALID_INTERNAL_KEY", 403
    ROLE_EXCEEDS_CALLER_PERMISSIONS = "ROLE_EXCEEDS_CALLER_PERMISSIONS", 403

    NOT_FOUND = "NOT_FOUND", 404
    USER_NOT_FOUND = "USER_NOT_FOUND", 404
    PROFILE_NOT_FOUND = "PROFILE_NOT_FOUND", 404
    ADDRESS_NOT_FOUND = "ADDRESS_NOT_FOUND", 404
    ROLE_NOT_FOUND = "ROLE_NOT_FOUND", 404
    PERMISSION_NOT_FOUND = "PERMISSION_NOT_FOUND", 404
    USER_ROLE_NOT_ASSIGNED = "USER_ROLE_NOT_ASSIGNED", 404

    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED", 405

    EMAIL_ALREADY_EXISTS = "EMAIL_ALREADY_EXISTS", 409
    USERNAME_ALREADY_EXISTS = "USERNAME_ALREADY_EXISTS", 409
    ROLE_ALREADY_EXISTS = "ROLE_ALREADY_EXISTS", 409
    ROLE_IN_USE = "ROLE_IN_USE", 409
    SYSTEM_ROLE_PROTECTED = "SYSTEM_ROLE_PROTECTED", 409
    ADMIN_ROLE_PERMISSIONS_REQUIRED = "ADMIN_ROLE_PERMISSIONS_REQUIRED", 409
    LAST_ADMIN = "LAST_ADMIN", 409

    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR", 500


class AppError(Exception):
    """A business rule said no. `app/main.py` turns it into the error envelope."""

    def __init__(self, code: ErrorCode) -> None:
        super().__init__(code.value)
        self.code = code
