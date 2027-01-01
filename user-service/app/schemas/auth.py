from app.schemas.common import RequestModel, ResponseModel
from app.schemas.rules import (
    Email,
    ExistingPassword,
    FullName,
    LoginIdentifier,
    NewPassword,
    OptionalPhone,
    ResetToken,
    Username,
)
from app.schemas.user import UserDto


class RegisterRequest(RequestModel):
    email: Email
    username: Username
    password: NewPassword
    full_name: FullName
    phone: OptionalPhone | None = None


class LoginRequest(RequestModel):
    identifier: LoginIdentifier
    password: ExistingPassword


class ForgotPasswordRequest(RequestModel):
    email: Email


class ResetPasswordRequest(RequestModel):
    token: ResetToken
    new_password: NewPassword


class LoginDto(ResponseModel):
    access_token: str
    token_type: str = "Bearer"
    # Seconds.
    expires_in: int
    user: UserDto
