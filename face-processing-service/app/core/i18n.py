"""User-facing text in English and Vietnamese, and the language of the current request.

`RequestIdMiddleware` sets the language from `Accept-Language` (rules:
`infra/docs/adr/0007-english-and-vietnamese.md`). Text is looked up while a request is handled,
never at import time. Errors raised below the routers extend `LocalizedError`: they carry a
message key and its parameters, and `localized()` gives the text. `str(error)` is always English,
for logs.
"""
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Literal

Language = Literal["en", "vi"]
DEFAULT_LANGUAGE: Language = "en"

language_var: ContextVar[Language] = ContextVar("language", default=DEFAULT_LANGUAGE)

MESSAGES: dict[Language, dict[str, str]] = {
    "en": {
        "success": "Success",
        # Responses that carry no text of their own, by HTTP status.
        "http.400": "The request is not valid.",
        "http.401": "You are not signed in.",
        "http.403": "You do not have access.",
        "http.404": "The resource was not found.",
        "http.405": "This method is not supported.",
        "http.409": "The data is in conflict.",
        "http.500": "Something went wrong. Please try again later.",
        "validation.failed": "The data is not valid.",
        # `validation.<pydantic error type>`, used in `error.details`.
        "validation.invalid": "This value is not valid.",
        "validation.missing": "This field is required.",
        "validation.string_type": "Must be text.",
        "validation.int_parsing": "Must be a whole number.",
        "validation.int_type": "Must be a whole number.",
        "validation.int_from_float": "Must be a whole number.",
        "validation.greater_than_equal": "Must be {ge:g} or more.",
        "validation.less_than_equal": "Must be {le:g} or less.",
        "validation.enum": "Must be one of: {expected}.",
        "validation.uuid_parsing": "Must be a valid UUID.",
        "validation.date_from_datetime_parsing": "Must be a date in the format YYYY-MM-DD.",
        "validation.date_from_datetime_inexact": "Must be a date in the format YYYY-MM-DD.",
        "validation.json_invalid": "The body is not valid JSON.",
        "header.user_id_missing": "The 'X-User-Id' header is required.",
        "header.user_id_invalid": "The 'X-User-Id' header must be a valid UUID.",
        "internal.forbidden": "You do not have internal access.",
        "range.invalid": "The date range is not valid.",
        "range.from_after_to": "The start date must be on or before the end date.",
        "range.too_long": "The date range can be at most {max_days} days.",
        "model.invalid_version": "The version name is not valid.",
        "model.invalid_file_name": "The file name is not valid.",
        "model.version_not_found": "The model version was not found.",
        "model.file_not_found": "The report file was not found.",
        "model.file_too_large": "The report file is too large.",
        "model.load_failed": "Cannot load this version: {reason}.",
        "model.rule_mode": "The service is configured to use the threshold rules.",
        "model.reason.missing_file": "a model file is missing",
        "model.reason.bad_card": "the model card cannot be read",
        "model.reason.feature_schema": "the feature schema does not match",
        "model.reason.classes": "the class list is not valid",
        "model.reason.library": "the library version is not compatible",
        "model.reason.model_file": "the model file cannot be loaded",
        "upload.unsupported_type": (
            "The file type '{content_type}' is not supported. "
            "Use image/jpeg, image/png or image/webp."
        ),
        "upload.too_large": "The photo is too large. The maximum file size is 10MB.",
        "image.too_many_pixels": "The photo is too large. The maximum is {max_megapixels:g} megapixels.",
        "image.unreadable": "Cannot read the photo. The file may be damaged or not a real image.",
        "face.not_found": "No face was found in the uploaded photo.",
        "face.multiple": "More than one face was found. Please upload a photo with exactly one face.",
        "face.too_small": "The face is too small in the photo. Please move closer.",
        "face.turned": "The face is turned too far. Please look straight at the camera and try again.",
        "face.unusable": (
            "Cannot analyze the face in this photo. "
            "Please take a clear photo and look straight at the camera."
        ),
        "analysis.history_not_found": "The analysis was not found in your history.",
        "analysis.none_for_user": "The user has no face analysis yet.",
        "analysis.not_found": "The face analysis was not found.",
    },
    "vi": {
        "success": "Thành công",
        "http.400": "Yêu cầu không hợp lệ.",
        "http.401": "Chưa xác thực.",
        "http.403": "Không có quyền truy cập.",
        "http.404": "Không tìm thấy tài nguyên.",
        "http.405": "Phương thức không được hỗ trợ.",
        "http.409": "Xung đột dữ liệu.",
        "http.500": "Lỗi hệ thống, vui lòng thử lại sau.",
        "validation.failed": "Dữ liệu không hợp lệ.",
        "validation.invalid": "Giá trị không hợp lệ.",
        "validation.missing": "Trường này là bắt buộc.",
        "validation.string_type": "Phải là chuỗi ký tự.",
        "validation.int_parsing": "Phải là số nguyên.",
        "validation.int_type": "Phải là số nguyên.",
        "validation.int_from_float": "Phải là số nguyên.",
        "validation.greater_than_equal": "Phải lớn hơn hoặc bằng {ge:g}.",
        "validation.less_than_equal": "Phải nhỏ hơn hoặc bằng {le:g}.",
        "validation.enum": "Phải là một trong các giá trị: {expected}.",
        "validation.uuid_parsing": "Phải là UUID hợp lệ.",
        "validation.date_from_datetime_parsing": "Phải là ngày theo định dạng YYYY-MM-DD.",
        "validation.date_from_datetime_inexact": "Phải là ngày theo định dạng YYYY-MM-DD.",
        "validation.json_invalid": "Nội dung không phải là JSON hợp lệ.",
        "header.user_id_missing": "Thiếu header bắt buộc 'X-User-Id'.",
        "header.user_id_invalid": "Header 'X-User-Id' phải là UUID hợp lệ.",
        "internal.forbidden": "Không có quyền truy cập nội bộ",
        "range.invalid": "Khoảng thời gian không hợp lệ",
        "range.from_after_to": "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc",
        "range.too_long": "Khoảng thời gian tối đa là {max_days} ngày",
        "model.invalid_version": "Tên phiên bản không hợp lệ",
        "model.invalid_file_name": "Tên tệp không hợp lệ",
        "model.version_not_found": "Không tìm thấy phiên bản mô hình",
        "model.file_not_found": "Không tìm thấy tệp báo cáo",
        "model.file_too_large": "Tệp báo cáo quá lớn",
        "model.load_failed": "Không thể nạp phiên bản này: {reason}",
        "model.rule_mode": "Service đang ở chế độ luật ngưỡng do cấu hình",
        "model.reason.missing_file": "thiếu tệp mô hình",
        "model.reason.bad_card": "không đọc được model card",
        "model.reason.feature_schema": "lược đồ đặc trưng không khớp",
        "model.reason.classes": "danh sách lớp không hợp lệ",
        "model.reason.library": "phiên bản thư viện không tương thích",
        "model.reason.model_file": "không nạp được tệp mô hình",
        "upload.unsupported_type": (
            "Định dạng tệp '{content_type}' không được hỗ trợ — "
            "chỉ chấp nhận image/jpeg, image/png, hoặc image/webp."
        ),
        "upload.too_large": "Ảnh quá lớn — dung lượng tối đa cho phép là 10MB.",
        "image.too_many_pixels": (
            "Ảnh quá lớn — kích thước tối đa cho phép là {max_megapixels:g} triệu điểm ảnh."
        ),
        "image.unreadable": "Không thể đọc ảnh — tệp có thể bị hỏng hoặc không phải là ảnh thật.",
        "face.not_found": "Không phát hiện khuôn mặt nào trong ảnh đã tải lên.",
        "face.multiple": "Phát hiện nhiều khuôn mặt — vui lòng tải lên ảnh chỉ có đúng 1 khuôn mặt.",
        "face.too_small": "Khuôn mặt quá nhỏ trong ảnh — vui lòng chụp gần hơn.",
        "face.turned": (
            "Khuôn mặt đang quay nghiêng quá nhiều — vui lòng nhìn thẳng vào camera và chụp lại."
        ),
        "face.unusable": (
            "Không thể phân tích khuôn mặt trong ảnh — vui lòng chụp lại rõ mặt, nhìn thẳng."
        ),
        "analysis.history_not_found": "Không tìm thấy lịch sử phân tích.",
        "analysis.none_for_user": "Người dùng chưa có kết quả phân tích khuôn mặt.",
        "analysis.not_found": "Không tìm thấy kết quả phân tích khuôn mặt.",
    },
}


@dataclass(frozen=True)
class Message:
    """A message key with its parameters, turned into text later by `text()`. A parameter may
    itself be a `Message`."""

    key: str
    params: Mapping[str, Any] = field(default_factory=dict)

    def text(self, language: Language | None = None) -> str:
        return translate(self.key, self.params, language)


class LocalizedError(Exception):
    """Base of the domain errors whose text is shown to the user."""

    def __init__(self, key: str, **params: Any) -> None:
        self.message = Message(key, params)
        super().__init__(self.message.text(DEFAULT_LANGUAGE))

    def localized(self) -> str:
        """The text in the language of the current request."""
        return self.message.text()


def parse_accept_language(header: str | None) -> Language:
    """`vi` when the first language tag is `vi` or `vi-*`, otherwise `en`."""
    first_tag = (header or "").split(",")[0].split(";")[0].strip().lower()
    return "vi" if first_tag == "vi" or first_tag.startswith("vi-") else DEFAULT_LANGUAGE


def translate(
    key: str, params: Mapping[str, Any] | None = None, language: Language | None = None
) -> str:
    """Text of `key` in `language` (default: the language of the current request)."""
    language = language or language_var.get()
    values = {
        name: value.text(language) if isinstance(value, Message) else value
        for name, value in (params or {}).items()
    }
    return MESSAGES[language][key].format(**values)


def http_message(status_code: int) -> str:
    """General text for an HTTP status, for errors that carry none."""
    key = f"http.{status_code}"
    if key not in MESSAGES[DEFAULT_LANGUAGE]:
        key = "http.500" if status_code >= 500 else "http.400"
    return translate(key)


def validation_message(error: Mapping[str, Any]) -> str:
    """Text for one pydantic error (an item of `exc.errors()`)."""
    key = f"validation.{error['type']}"
    if key not in MESSAGES[DEFAULT_LANGUAGE]:
        key = "validation.invalid"
    params = dict(error.get("ctx") or {})
    if "expected" in params:
        # pydantic joins the allowed values with an English "or".
        params["expected"] = str(params["expected"]).replace(" or ", ", ")
    return translate(key, params)
