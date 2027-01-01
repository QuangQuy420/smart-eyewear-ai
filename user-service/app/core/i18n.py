"""Message catalog (English and Vietnamese) and the language of the current request.

`LanguageMiddleware` stores the language in a context variable, so `t("auth.login")` works
anywhere during a request. Logs are always in English.
"""
from contextvars import ContextVar
from typing import Literal

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

Language = Literal["en", "vi"]
DEFAULT_LANGUAGE: Language = "en"

# `validation.<field>.<rule>`: field as in the JSON body, rule from `app/schemas/rules.py`.
MESSAGES: dict[Language, dict[str, str]] = {
    "en": {
        "auth.register": "Account created",
        "auth.login": "Logged in",
        "auth.forgotPassword": "If the email exists, password reset instructions were created",
        "auth.resetPassword": "Password reset",
        "user.list": "Users loaded",
        "user.profile": "Profile loaded",
        "user.updateProfile": "Profile updated",
        "user.changePassword": "Password changed",
        "user.assignRole": "Role assigned to the user",
        "user.removeRole": "Role removed from the user",
        "user.permissions": "User permissions loaded",
        "address.list": "Addresses loaded",
        "address.create": "Address added",
        "address.update": "Address updated",
        "address.delete": "Address deleted",
        "role.list": "Roles loaded",
        "role.create": "Role created",
        "role.update": "Role updated",
        "role.delete": "Role deleted",
        "permission.list": "Permissions loaded",
        "error.BAD_REQUEST": "The request is not valid",
        "error.VALIDATION_FAILED": "The input is not valid",
        "error.CURRENT_PASSWORD_INCORRECT": "The current password is incorrect",
        "error.NEW_PASSWORD_SAME_AS_CURRENT": (
            "The new password must be different from the current password"
        ),
        "error.RESET_TOKEN_INVALID": "The reset token is not valid",
        "error.RESET_TOKEN_EXPIRED": "The reset token has expired",
        "error.RESET_TOKEN_USED": "The reset token was already used",
        "error.INVALID_TOKEN": "The token is not valid or has expired",
        "error.INVALID_CREDENTIALS": "Incorrect email, username or password",
        "error.FORBIDDEN": "You do not have permission to do this",
        "error.INVALID_INTERNAL_KEY": "The internal request is not valid",
        "error.ROLE_EXCEEDS_CALLER_PERMISSIONS": (
            "You cannot give permissions that you do not have yourself"
        ),
        "error.NOT_FOUND": "Not found",
        "error.USER_NOT_FOUND": "User not found",
        "error.PROFILE_NOT_FOUND": "User profile not found",
        "error.ADDRESS_NOT_FOUND": "Address not found",
        "error.ROLE_NOT_FOUND": "Role not found",
        "error.PERMISSION_NOT_FOUND": "Permission not found",
        "error.USER_ROLE_NOT_ASSIGNED": "The user does not have this role",
        "error.METHOD_NOT_ALLOWED": "This method is not allowed",
        "error.EMAIL_ALREADY_EXISTS": "This email is already in use",
        "error.USERNAME_ALREADY_EXISTS": "This username is already in use",
        "error.ROLE_ALREADY_EXISTS": "This role name already exists",
        "error.ROLE_IN_USE": "Cannot delete a role that is assigned to users",
        "error.SYSTEM_ROLE_PROTECTED": "A system role cannot be renamed or deleted",
        "error.ADMIN_ROLE_PERMISSIONS_REQUIRED": (
            "The ADMIN role must keep the permissions to manage roles and user roles"
        ),
        "error.LAST_ADMIN": "Cannot remove the ADMIN role from the last administrator",
        "error.INTERNAL_SERVER_ERROR": "Something went wrong on our side",
        "validation.invalidValue": "This value is not valid",
        "validation.email.required": "Enter an email",
        "validation.email.maxLength": "The email can have at most 50 characters",
        "validation.email.format": "The email format is not valid",
        "validation.username.required": "Enter a username",
        "validation.username.length": "The username must have 4 to 30 characters",
        "validation.username.format": (
            "The username can only contain letters, numbers and underscores"
        ),
        "validation.identifier.required": "Enter an email or username",
        "validation.identifier.maxLength": "The email or username can have at most 50 characters",
        "validation.password.required": "Enter a password",
        "validation.password.length": "The password must have 8 to 24 characters",
        "validation.password.maxLength": "The password can have at most 24 characters",
        "validation.password.format": "The password must have at least one letter and one number",
        "validation.currentPassword.required": "Enter the current password",
        "validation.currentPassword.maxLength": (
            "The current password can have at most 24 characters"
        ),
        "validation.newPassword.required": "Enter a new password",
        "validation.newPassword.length": "The new password must have 8 to 24 characters",
        "validation.newPassword.format": (
            "The new password must have at least one letter and one number"
        ),
        "validation.token.required": "The reset token is required",
        "validation.fullName.required": "Enter a full name",
        "validation.fullName.length": "The full name must have 2 to 50 characters",
        "validation.fullName.format": "The full name contains characters that are not allowed",
        "validation.phone.format": "The phone number must have 10 digits and start with 0",
        "validation.avatarUrl.maxLength": "The avatar URL can have at most 500 characters",
        "validation.dateOfBirth.past": "The date of birth must be in the past",
        "validation.receiverName.required": "Enter the receiver's name",
        "validation.receiverName.length": "The receiver's name must have 2 to 100 characters",
        "validation.receiverPhone.required": "Enter a phone number",
        "validation.receiverPhone.format": (
            "The phone number must have 10 digits and start with 0"
        ),
        "validation.address.required": "Enter an address",
        "validation.address.maxLength": "The address can have at most 255 characters",
        "validation.name.required": "Enter a role name",
        "validation.name.length": "The role name must have 2 to 50 characters",
        "validation.description.maxLength": "The description can have at most 255 characters",
        "validation.permissionIds.required": "The permission list is required",
        "validation.roleId.required": "roleId is required",
    },
    "vi": {
        "auth.register": "Đăng ký tài khoản thành công",
        "auth.login": "Đăng nhập thành công",
        "auth.forgotPassword": "Nếu email tồn tại, hướng dẫn đặt lại mật khẩu đã được tạo",
        "auth.resetPassword": "Đặt lại mật khẩu thành công",
        "user.list": "Lấy danh sách người dùng thành công",
        "user.profile": "Lấy thông tin cá nhân thành công",
        "user.updateProfile": "Cập nhật thông tin cá nhân thành công",
        "user.changePassword": "Đổi mật khẩu thành công",
        "user.assignRole": "Gán vai trò cho người dùng thành công",
        "user.removeRole": "Gỡ vai trò khỏi người dùng thành công",
        "user.permissions": "Lấy danh sách quyền của người dùng thành công",
        "address.list": "Lấy danh sách địa chỉ thành công",
        "address.create": "Thêm địa chỉ thành công",
        "address.update": "Cập nhật địa chỉ thành công",
        "address.delete": "Xóa địa chỉ thành công",
        "role.list": "Lấy danh sách vai trò thành công",
        "role.create": "Tạo vai trò thành công",
        "role.update": "Cập nhật vai trò thành công",
        "role.delete": "Xóa vai trò thành công",
        "permission.list": "Lấy danh sách quyền thành công",
        "error.BAD_REQUEST": "Yêu cầu không hợp lệ",
        "error.VALIDATION_FAILED": "Dữ liệu đầu vào không hợp lệ",
        "error.CURRENT_PASSWORD_INCORRECT": "Mật khẩu hiện tại không chính xác",
        "error.NEW_PASSWORD_SAME_AS_CURRENT": "Mật khẩu mới không được giống mật khẩu hiện tại",
        "error.RESET_TOKEN_INVALID": "Reset token không hợp lệ",
        "error.RESET_TOKEN_EXPIRED": "Reset token đã hết hạn",
        "error.RESET_TOKEN_USED": "Reset token đã được sử dụng",
        "error.INVALID_TOKEN": "Token không hợp lệ hoặc đã hết hạn",
        "error.INVALID_CREDENTIALS": "Email, username hoặc mật khẩu không chính xác",
        "error.FORBIDDEN": "Bạn không có quyền thực hiện thao tác này",
        "error.INVALID_INTERNAL_KEY": "Yêu cầu nội bộ không hợp lệ",
        "error.ROLE_EXCEEDS_CALLER_PERMISSIONS": (
            "Bạn không thể cấp quyền mà chính bạn chưa có"
        ),
        "error.NOT_FOUND": "Không tìm thấy",
        "error.USER_NOT_FOUND": "Không tìm thấy người dùng",
        "error.PROFILE_NOT_FOUND": "Không tìm thấy hồ sơ người dùng",
        "error.ADDRESS_NOT_FOUND": "Không tìm thấy địa chỉ",
        "error.ROLE_NOT_FOUND": "Không tìm thấy vai trò",
        "error.PERMISSION_NOT_FOUND": "Không tìm thấy quyền",
        "error.USER_ROLE_NOT_ASSIGNED": "Người dùng chưa được gán vai trò này",
        "error.METHOD_NOT_ALLOWED": "Phương thức không được hỗ trợ",
        "error.EMAIL_ALREADY_EXISTS": "Email đã được sử dụng",
        "error.USERNAME_ALREADY_EXISTS": "Username đã được sử dụng",
        "error.ROLE_ALREADY_EXISTS": "Tên vai trò đã tồn tại",
        "error.ROLE_IN_USE": "Không thể xóa vai trò đang được gán cho người dùng",
        "error.SYSTEM_ROLE_PROTECTED": "Không thể đổi tên hoặc xóa vai trò hệ thống",
        "error.ADMIN_ROLE_PERMISSIONS_REQUIRED": (
            "Vai trò ADMIN phải giữ quyền quản lý vai trò và quản lý vai trò người dùng"
        ),
        "error.LAST_ADMIN": "Không thể gỡ vai trò ADMIN khỏi quản trị viên cuối cùng",
        "error.INTERNAL_SERVER_ERROR": "Đã xảy ra lỗi hệ thống",
        "validation.invalidValue": "Giá trị không hợp lệ",
        "validation.email.required": "Email không được để trống",
        "validation.email.maxLength": "Email không được vượt quá 50 ký tự",
        "validation.email.format": "Email không đúng định dạng",
        "validation.username.required": "Username không được để trống",
        "validation.username.length": "Username phải từ 4 đến 30 ký tự",
        "validation.username.format": "Username chỉ được chứa chữ cái, số và dấu gạch dưới",
        "validation.identifier.required": "Email hoặc username không được để trống",
        "validation.identifier.maxLength": "Email hoặc username không được vượt quá 50 ký tự",
        "validation.password.required": "Mật khẩu không được để trống",
        "validation.password.length": "Mật khẩu phải từ 8 đến 24 ký tự",
        "validation.password.maxLength": "Mật khẩu không được vượt quá 24 ký tự",
        "validation.password.format": "Mật khẩu phải chứa ít nhất một chữ cái và một chữ số",
        "validation.currentPassword.required": "Mật khẩu hiện tại không được để trống",
        "validation.currentPassword.maxLength": "Mật khẩu hiện tại không được vượt quá 24 ký tự",
        "validation.newPassword.required": "Mật khẩu mới không được để trống",
        "validation.newPassword.length": "Mật khẩu mới phải từ 8 đến 24 ký tự",
        "validation.newPassword.format": (
            "Mật khẩu mới phải chứa ít nhất một chữ cái và một chữ số"
        ),
        "validation.token.required": "Reset token không được để trống",
        "validation.fullName.required": "Họ tên không được để trống",
        "validation.fullName.length": "Họ tên phải từ 2 đến 50 ký tự",
        "validation.fullName.format": "Họ tên chứa ký tự không hợp lệ",
        "validation.phone.format": "Số điện thoại phải gồm 10 chữ số và bắt đầu bằng 0",
        "validation.avatarUrl.maxLength": (
            "Đường dẫn ảnh đại diện không được vượt quá 500 ký tự"
        ),
        "validation.dateOfBirth.past": "Ngày sinh phải là ngày trong quá khứ",
        "validation.receiverName.required": "Tên người nhận không được để trống",
        "validation.receiverName.length": "Tên người nhận phải từ 2 đến 100 ký tự",
        "validation.receiverPhone.required": "Số điện thoại không được để trống",
        "validation.receiverPhone.format": (
            "Số điện thoại phải gồm 10 chữ số và bắt đầu bằng 0"
        ),
        "validation.address.required": "Địa chỉ không được để trống",
        "validation.address.maxLength": "Địa chỉ không được vượt quá 255 ký tự",
        "validation.name.required": "Tên vai trò không được để trống",
        "validation.name.length": "Tên vai trò phải từ 2 đến 50 ký tự",
        "validation.description.maxLength": "Mô tả không được vượt quá 255 ký tự",
        "validation.permissionIds.required": "Danh sách quyền không được để trống",
        "validation.roleId.required": "roleId không được để trống",
    },
}

_language: ContextVar[Language] = ContextVar("language", default=DEFAULT_LANGUAGE)


def parse_language(accept_language: str | None) -> Language:
    """`vi` when the first language tag is `vi` or `vi-*`, else `en`. Quality values are ignored."""
    first_tag = (accept_language or "").split(",")[0].split(";")[0].strip().lower()
    return "vi" if first_tag.split("-")[0] == "vi" else "en"


def t(key: str) -> str:
    """The text of `key` in the language of the current request."""
    return MESSAGES[_language.get()][key]


class LanguageMiddleware:
    """Pure ASGI, so endpoints and exception handlers see the context variable it sets."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            _language.set(parse_language(Headers(scope=scope).get("accept-language")))
        await self.app(scope, receive, send)
