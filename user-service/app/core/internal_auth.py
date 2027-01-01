"""`X-Internal-Key` check for the `/internal/*` endpoints (service-to-service only)."""
import hmac

from fastapi import Depends, Header

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode


def require_internal_key(
    # Optional here, so that a missing header gives 403 and not a validation error.
    x_internal_key: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    # Bytes, because `compare_digest` raises on non-ASCII strings.
    if not hmac.compare_digest(
        (x_internal_key or "").encode(), settings.INTERNAL_API_KEY.encode()
    ):
        raise AppError(ErrorCode.INVALID_INTERNAL_KEY)
