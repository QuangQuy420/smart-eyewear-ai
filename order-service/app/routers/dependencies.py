"""What the routers need from the application (built in `app/main.py`)."""
from dataclasses import dataclass
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Header, Query, Request
from pydantic import BeforeValidator

from app.core.errors import ValidationFailedError
from app.db.enums import OrderStatus
from app.schemas.common import PageParams
from app.services.cart_service import CartService
from app.services.checkout_service import CheckoutService
from app.services.order_service import OrderService
from app.services.saga_log_service import SagaLogService
from app.services.settings_service import SettingsService

_MAX_LIMIT = 100
_MAX_PAGE = 2**31 - 1


@dataclass(frozen=True)
class Services:
    carts: CartService
    checkout: CheckoutService
    orders: OrderService
    saga_logs: SagaLogService
    settings: SettingsService


def _services(request: Request) -> Services:
    return request.app.state.services


def _page_params(
    page: Annotated[int, Query(le=_MAX_PAGE)] = 1, limit: Annotated[int, Query()] = 20
) -> PageParams:
    # Not declared as constraints of the parameters, because these two have their own messages.
    if page < 1:
        raise ValidationFailedError("validation.page")
    if not 1 <= limit <= _MAX_LIMIT:
        raise ValidationFailedError("validation.limit", max=_MAX_LIMIT)
    return PageParams(page=page, limit=limit)


def _empty_as_none(value: Any) -> Any:
    return None if value == "" else value


ServicesDep = Annotated[Services, Depends(_services)]
PageDep = Annotated[PageParams, Depends(_page_params)]
# `?status=` means the same as no filter.
StatusFilter = Annotated[OrderStatus | None, BeforeValidator(_empty_as_none), Query()]
# The signed-in admin, set by api-gateway.
ActingUserId = Annotated[UUID, Header(alias="X-User-Id")]
