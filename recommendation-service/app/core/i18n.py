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

# For calls to other services whose `message` never reaches the user.
SERVICE_LANGUAGE_HEADERS = {"Accept-Language": DEFAULT_LANGUAGE}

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
        "validation.string_too_short": "Must have at least {min_length} character(s).",
        "validation.string_too_long": "Must have at most {max_length} character(s).",
        "validation.too_short": "Must have at least {min_length} item(s).",
        "validation.too_long": "Must have at most {max_length} item(s).",
        "validation.int_parsing": "Must be a whole number.",
        "validation.int_type": "Must be a whole number.",
        "validation.int_from_float": "Must be a whole number.",
        "validation.float_parsing": "Must be a number.",
        "validation.float_type": "Must be a number.",
        "validation.greater_than": "Must be greater than {gt:g}.",
        "validation.greater_than_equal": "Must be {ge:g} or more.",
        "validation.less_than_equal": "Must be {le:g} or less.",
        "validation.enum": "Must be one of: {expected}.",
        "validation.literal_error": "Must be one of: {expected}.",
        "validation.uuid_parsing": "Must be a valid UUID.",
        "validation.date_from_datetime_parsing": "Must be a date in the format YYYY-MM-DD.",
        "validation.date_from_datetime_inexact": "Must be a date in the format YYYY-MM-DD.",
        "validation.datetime_from_date_parsing": "Must be a valid date and time.",
        "validation.timezone_aware": "Must include a time zone.",
        "validation.json_invalid": "The body is not valid JSON.",
        "validation.last_message_not_from_user": "The last message must be from the user.",
        "header.user_id_missing": "The 'X-User-Id' header is required.",
        "header.user_id_invalid": "The 'X-User-Id' header must be a valid UUID.",
        "internal.forbidden": "You do not have internal access.",
        "behavior_store.unavailable": "Cannot read the behavior data. Please try again later.",
        "product_service.timeout": "product-service did not respond in time.",
        "product_service.error_status": "product-service returned an error: {status}.",
        "product_service.unreachable": "Cannot connect to product-service.",
        "product_service.invalid_response": "product-service returned invalid data.",
        "ai.not_configured": "The AI assistant is not set up.",
        "ai.timeout": "The AI service did not respond in time.",
        "ai.unreachable": "Cannot connect to the AI service.",
        "ai.overloaded": "The AI service is busy. Please try again later.",
        "ai.error_status": "The AI service returned an error: {status}.",
        "ai.invalid_response": "The AI service returned invalid data.",
        "chat.picks_do_not_fit": "Sorry, the frames I picked do not match what you asked for. Could you tell me a little more about what you like, so I can look again?",
        "range.invalid": "The date range is not valid.",
        "range.from_after_to": "The start date must be on or before the end date.",
        "range.too_long": "The date range can be at most {max_days} days.",
        "model.invalid_version": "The version name is not valid.",
        "model.invalid_file_name": "The file name is not valid.",
        "model.version_not_found": "The model version was not found.",
        "model.file_not_found": "The report file was not found.",
        "model.file_too_large": "The report file is too large.",
        "model.load_failed": "Cannot load this version: {reason}.",
        "model.reason.missing_files": "a model file is missing",
        "model.reason.bad_card": "the model card cannot be read",
        "model.reason.schema_mismatch": "the feature schema does not match",
        "model.reason.incomplete_card": "the model card lacks required information",
        "model.reason.bad_model_file": "the model file cannot be loaded",
        "reason.face_shape": "Suits {face_shape} faces",
        "reason.frame_shape": "Similar to frames you often view",
        "reason.brand": "From a brand you like",
        "reason.price": "In your price range",
        "reason.popular": "Popular with other customers",
        "face_shape.OVAL": "oval",
        "face_shape.ROUND": "round",
        "face_shape.SQUARE": "square",
        "face_shape.HEART": "heart-shaped",
        "face_shape.DIAMOND": "diamond-shaped",
        "face_shape.OBLONG": "oblong",
        # Names of web pages and features the chat assistant points to, as the user sees them.
        "site.my_orders": "My orders",
        "site.face_analysis": "Face analysis",
        "site.try_on": "Try on",
        "site.contact": "Contact & FAQ",
        "site.address": "123 Nguyen Van Cu, Ward 4, District 5, Ho Chi Minh City",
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
        "validation.string_too_short": "Phải có ít nhất {min_length} ký tự.",
        "validation.string_too_long": "Chỉ được có tối đa {max_length} ký tự.",
        "validation.too_short": "Phải có ít nhất {min_length} phần tử.",
        "validation.too_long": "Chỉ được có tối đa {max_length} phần tử.",
        "validation.int_parsing": "Phải là số nguyên.",
        "validation.int_type": "Phải là số nguyên.",
        "validation.int_from_float": "Phải là số nguyên.",
        "validation.float_parsing": "Phải là số.",
        "validation.float_type": "Phải là số.",
        "validation.greater_than": "Phải lớn hơn {gt:g}.",
        "validation.greater_than_equal": "Phải lớn hơn hoặc bằng {ge:g}.",
        "validation.less_than_equal": "Phải nhỏ hơn hoặc bằng {le:g}.",
        "validation.enum": "Phải là một trong các giá trị: {expected}.",
        "validation.literal_error": "Phải là một trong các giá trị: {expected}.",
        "validation.uuid_parsing": "Phải là UUID hợp lệ.",
        "validation.date_from_datetime_parsing": "Phải là ngày theo định dạng YYYY-MM-DD.",
        "validation.date_from_datetime_inexact": "Phải là ngày theo định dạng YYYY-MM-DD.",
        "validation.datetime_from_date_parsing": "Phải là ngày giờ hợp lệ.",
        "validation.timezone_aware": "Phải có múi giờ.",
        "validation.json_invalid": "Nội dung không phải là JSON hợp lệ.",
        "validation.last_message_not_from_user": "Tin nhắn cuối cùng phải là của người dùng.",
        "header.user_id_missing": "Thiếu header bắt buộc 'X-User-Id'.",
        "header.user_id_invalid": "Header 'X-User-Id' phải là UUID hợp lệ.",
        "internal.forbidden": "Không có quyền truy cập nội bộ",
        "behavior_store.unavailable": "Không thể đọc dữ liệu hành vi, vui lòng thử lại sau.",
        "product_service.timeout": "product-service không phản hồi kịp thời.",
        "product_service.error_status": "product-service trả về lỗi: {status}.",
        "product_service.unreachable": "Không thể kết nối tới product-service.",
        "product_service.invalid_response": "product-service trả về dữ liệu không hợp lệ.",
        "ai.not_configured": "Tính năng tư vấn AI chưa được cấu hình.",
        "ai.timeout": "Dịch vụ AI không phản hồi kịp thời.",
        "ai.unreachable": "Không thể kết nối tới dịch vụ AI.",
        "ai.overloaded": "Dịch vụ AI đang quá tải, vui lòng thử lại sau.",
        "ai.error_status": "Dịch vụ AI trả về lỗi: {status}.",
        "ai.invalid_response": "Dịch vụ AI trả về dữ liệu không hợp lệ.",
        "chat.picks_do_not_fit": "Xin lỗi bạn, các mẫu mình vừa chọn chưa đúng với yêu cầu của bạn. Bạn cho mình biết thêm về sở thích của bạn để mình tìm lại nhé?",
        "range.invalid": "Khoảng thời gian không hợp lệ",
        "range.from_after_to": "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc",
        "range.too_long": "Khoảng thời gian tối đa là {max_days} ngày",
        "model.invalid_version": "Tên phiên bản không hợp lệ",
        "model.invalid_file_name": "Tên tệp không hợp lệ",
        "model.version_not_found": "Không tìm thấy phiên bản mô hình",
        "model.file_not_found": "Không tìm thấy tệp báo cáo",
        "model.file_too_large": "Tệp báo cáo quá lớn",
        "model.load_failed": "Không thể nạp phiên bản này: {reason}",
        "model.reason.missing_files": "thiếu tệp mô hình",
        "model.reason.bad_card": "không đọc được model card",
        "model.reason.schema_mismatch": "lược đồ đặc trưng không khớp",
        "model.reason.incomplete_card": "model card thiếu thông tin bắt buộc",
        "model.reason.bad_model_file": "không nạp được tệp mô hình",
        "reason.face_shape": "Hợp dáng mặt {face_shape}",
        "reason.frame_shape": "Giống kiểu gọng bạn hay xem",
        "reason.brand": "Thương hiệu bạn yêu thích",
        "reason.price": "Trong khoảng giá bạn quan tâm",
        "reason.popular": "Được nhiều người mua",
        "face_shape.OVAL": "Oval",
        "face_shape.ROUND": "Tròn",
        "face_shape.SQUARE": "Vuông",
        "face_shape.HEART": "Tim",
        "face_shape.DIAMOND": "Kim cương",
        "face_shape.OBLONG": "Dài",
        "site.my_orders": "Đơn hàng của tôi",
        "site.face_analysis": "Phân tích khuôn mặt",
        "site.try_on": "Thử kính",
        "site.contact": "Liên hệ & FAQ",
        "site.address": "123 Nguyễn Văn Cừ, Phường 4, Quận 5, TP. Hồ Chí Minh",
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
