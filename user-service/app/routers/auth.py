"""`/api/v1/auth/*`: public endpoints for accounts and passwords."""
from fastapi import APIRouter, Depends, status

from app.core.i18n import t
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginDto,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from app.schemas.common import ApiResponse, ok
from app.schemas.user import UserDto
from app.services.auth_service import AuthService, get_auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest, service: AuthService = Depends(get_auth_service)
) -> ApiResponse[UserDto]:
    """Creates an account with the `CUSTOMER` role. 409 when the email or username is taken."""
    return ok(t("auth.register"), await service.register(body))


@router.post("/login")
async def login(
    body: LoginRequest, service: AuthService = Depends(get_auth_service)
) -> ApiResponse[LoginDto]:
    """Returns an access token. `identifier` is the email or the username."""
    return ok(t("auth.login"), await service.login(body))


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest, service: AuthService = Depends(get_auth_service)
) -> ApiResponse[None]:
    """Creates a reset token that works for 15 minutes. Same answer when the email is unknown.
    No email is sent; the token only appears in the log at DEBUG level."""
    await service.forgot_password(body)
    return ok(t("auth.forgotPassword"))


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest, service: AuthService = Depends(get_auth_service)
) -> ApiResponse[None]:
    """Sets a new password. The token works once, and all older access tokens stop working."""
    await service.reset_password(body)
    return ok(t("auth.resetPassword"))
