"""`X-Internal-Key` check of the service-to-service endpoints."""
import hmac

from fastapi import Depends, Header

from app.core.config import Settings, get_settings
from app.core.errors import InvalidInternalKeyError


def require_internal_key(
    # Optional, so that a missing header answers 403 and not a validation error.
    x_internal_key: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    expected = settings.INTERNAL_API_KEY.strip()
    # Bytes: `compare_digest` raises TypeError on non-ASCII text.
    if (
        not x_internal_key
        or not expected
        or not hmac.compare_digest(x_internal_key.encode(), expected.encode())
    ):
        raise InvalidInternalKeyError("internal.invalidKey")
