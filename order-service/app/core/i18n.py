"""User-facing text in English and Vietnamese, and the language of the current request.

Text is looked up while a request is handled, never earlier: errors and stored notes carry a
`Message` (a key with parameters). Rules: `infra/docs/adr/0007-english-and-vietnamese.md`.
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
        "http.badRequest": "Invalid request",
        "http.notFound": "This path does not exist",
        "http.internalError": "Something went wrong. Try again later.",
        "internal.invalidKey": "Invalid internal request",
        # Validation. `validation.<field>.<problem>` goes into `error.details`.
        "validation.failed": "Some of the data is not valid",
        "validation.invalid": "Invalid value",
        "validation.parameter": "Invalid parameter: {name}",
        "validation.missingHeader": "Missing required header: {name}",
        "validation.page": "The page must be 1 or more",
        "validation.limit": "The number of items per page must be from 1 to {max}",
        "validation.productId.required": "Choose a product",
        "validation.variantId.required": "Choose a product variant",
        "validation.quantity.required": "Enter a quantity",
        "validation.quantity.min": "The quantity must be more than 0",
        "validation.reason.required": "Enter a reason for the cancellation",
        "validation.reason.max": "The cancellation reason can have at most 1000 characters",
        "validation.receiverName.required": "Enter the name of the receiver",
        "validation.receiverName.max": "The name of the receiver can have at most 150 characters",
        "validation.receiverPhone.required": "Enter a phone number",
        "validation.receiverPhone.pattern": "The phone number is not valid",
        "validation.shippingAddress.required": "Enter a shipping address",
        "validation.shippingAddress.max": "The shipping address can have at most 500 characters",
        "validation.note.max": "The note can have at most 1000 characters",
        "validation.paymentMethod.required": "Choose a payment method",
        "validation.paymentMethod.max": "The payment method can have at most 30 characters",
        "validation.variantIds.required": "Choose at least 1 product to check out",
        "validation.status.required": "Choose an order status",
        "validation.intervalMs.required": "Enter the job interval",
        "validation.intervalMs.min": "The job interval must be at least 10000 milliseconds",
        "validation.stuckThresholdMinutes.required": "Enter the stuck order threshold",
        "validation.stuckThresholdMinutes.min": "The stuck order threshold must be at least 1 min",
        "validation.maxAttempts.required": "Enter the maximum number of retries",
        "validation.maxAttempts.min": "The maximum number of retries must be from 1 to 20",
        "validation.maxAttempts.max": "The maximum number of retries must be from 1 to 20",
        # Cart and products
        "cart.busy": "The cart is being updated. Try again.",
        "cart.notFound": "The cart does not exist or is empty",
        "cart.itemNotFound": "This product variant is not in the cart",
        "cart.quantityRange": "The quantity must be from 1 to {max}",
        "cart.insufficientStock": "Only {stock} left in stock",
        "product.notFound": "Product not found: {productId}",
        "product.invalidId": "The product has an invalid id",
        "product.notForSale": "This product is not for sale",
        "product.noPrice": "This product has no price yet",
        "product.invalidPrice": "The product price is not valid",
        "product.noVariants": "This product has no variants",
        "product.variantNotFound": "Product variant not found",
        "productService.rejected": "product-service rejected the request with status {status}",
        "productService.failed": "product-service has a problem",
        "productService.empty": "product-service returned no data",
        "productService.unreachable": "Cannot connect to product-service",
        # Checkout and orders
        "checkout.itemsNotInCart": "Some of the selected products are not in the cart",
        "checkout.cartChanged": "Your cart has changed. Check it again.",
        "checkout.keyTooLong": "Idempotency-Key can have at most {max} characters",
        "checkout.keyReused": "This Idempotency-Key was already used for a different request",
        "order.notFound": "Order not found",
        "order.justUpdated": "The order was just updated. Try again.",
        "order.cannotCancel": "Cannot cancel an order with status {status}",
        "order.invalidTransition": "Cannot change the status from {current} to {target}",
        "settings.notFound": "The reconciliation settings do not exist yet",
        # Order status notes
        "order.created": "Order created",
        "order.awaitingPayment": "Stock reserved, waiting for payment",
        "order.paymentCompleted": "Payment completed",
        "order.retriesExhausted": "Cancelled automatically after too many retries",
        "order.transferExpired": "Cancelled automatically: no bank transfer arrived in time",
        # Saga log entries
        "saga.stockReserveRequested": "Stock reservation requested",
        "saga.stockReserved": "Stock reserved",
        "saga.stockReserveRejected": "Stock reservation failed: {reason}",
        "saga.paymentRequested": "Payment requested",
        "saga.paymentCompleted": "Payment completed",
        "saga.latePayment": "Payment completed after the order was cancelled, it will be refunded",
        "saga.paymentFailed": "Payment failed: {reason}",
        "saga.stockReleaseRequested": "Stock release requested",
        "saga.transferExpired": "{reason}. Stock release requested.",
        "saga.refundRequested": "Refund requested",
        "saga.refunded": "Payment refunded",
        "saga.restockRequested": "Restock requested",
        "saga.resent": "Saga command sent again (attempt {attempt})",
        "saga.retriesExhausted": "All {attempts} automatic retries are used. The order was "
        "cancelled and its stock release requested.",
        "saga.retriesExhaustedDetail": "All {attempts} automatic retries are used",
        "saga.eventFailed": "An event could not be sent after many attempts ({event})",
        "saga.eventStillRetrying": "An event could not be sent after many attempts, still trying "
        "({event})",
        "saga.deadLettered": "Message '{event}' moved to the dead-letter queue after {count} "
        "redeliveries",
        # Reasons. An upper-case key is the `reasonCode` of an event.
        "reason.outOfStock": "Not enough stock",
        "reason.paymentFailed": "The payment failed",
        "reason.orderCancelled": "The order was cancelled",
        "reason.latePayment": "The payment arrived after the order was cancelled",
        "reason.INSUFFICIENT_STOCK": "Not enough stock for variant: {items}",
        "reason.PAYMENT_BELOW_MINIMUM": "The payment amount is below the minimum "
        "(minimum {minAmount} VND)",
        "reason.PAYMENT_METHOD_NOT_SUPPORTED": "This payment method is not supported: {method}",
        "reason.BANK_TRANSFER_DISABLED": "The shop does not accept bank transfers now. Choose "
        "another payment method.",
        "stock.shortage": "{variantId} (requested {requested}, available {available})",
        "stock.more": "and {count} more",
    },
    "vi": {
        "success": "Thành công",
        "http.badRequest": "Yêu cầu không hợp lệ",
        "http.notFound": "Không tìm thấy đường dẫn yêu cầu",
        "http.internalError": "Đã xảy ra lỗi trong hệ thống",
        "internal.invalidKey": "Yêu cầu nội bộ không hợp lệ",
        "validation.failed": "Dữ liệu gửi lên không hợp lệ",
        "validation.invalid": "Giá trị không hợp lệ",
        "validation.parameter": "Tham số không hợp lệ: {name}",
        "validation.missingHeader": "Thiếu header bắt buộc: {name}",
        "validation.page": "Trang phải lớn hơn hoặc bằng 1",
        "validation.limit": "Số lượng mỗi trang phải từ 1 đến {max}",
        "validation.productId.required": "Mã sản phẩm không được để trống",
        "validation.variantId.required": "Mã biến thể không được để trống",
        "validation.quantity.required": "Số lượng không được để trống",
        "validation.quantity.min": "Số lượng sản phẩm phải lớn hơn 0",
        "validation.reason.required": "Lý do hủy đơn không được để trống",
        "validation.reason.max": "Lý do hủy đơn tối đa 1000 ký tự",
        "validation.receiverName.required": "Tên người nhận không được để trống",
        "validation.receiverName.max": "Tên người nhận tối đa 150 ký tự",
        "validation.receiverPhone.required": "Số điện thoại không được để trống",
        "validation.receiverPhone.pattern": "Số điện thoại không hợp lệ",
        "validation.shippingAddress.required": "Địa chỉ giao hàng không được để trống",
        "validation.shippingAddress.max": "Địa chỉ giao hàng tối đa 500 ký tự",
        "validation.note.max": "Ghi chú tối đa 1000 ký tự",
        "validation.paymentMethod.required": "Phương thức thanh toán không được để trống",
        "validation.paymentMethod.max": "Phương thức thanh toán tối đa 30 ký tự",
        "validation.variantIds.required": "Vui lòng chọn ít nhất 1 sản phẩm để thanh toán",
        "validation.status.required": "Trạng thái đơn hàng không được để trống",
        "validation.intervalMs.required": "Chu kỳ chạy job không được để trống",
        "validation.intervalMs.min": "Chu kỳ chạy job phải tối thiểu 10000 mili-giây",
        "validation.stuckThresholdMinutes.required": "Ngưỡng phát hiện đơn bị kẹt không được để "
        "trống",
        "validation.stuckThresholdMinutes.min": "Ngưỡng phát hiện đơn bị kẹt phải tối thiểu 1 phút",
        "validation.maxAttempts.required": "Số lần thử lại tối đa không được để trống",
        "validation.maxAttempts.min": "Số lần thử lại tối đa phải từ 1 đến 20",
        "validation.maxAttempts.max": "Số lần thử lại tối đa phải từ 1 đến 20",
        "cart.busy": "Giỏ hàng đang được cập nhật, vui lòng thử lại",
        "cart.notFound": "Giỏ hàng không tồn tại hoặc đang trống",
        "cart.itemNotFound": "Biến thể sản phẩm không tồn tại trong giỏ hàng",
        "cart.quantityRange": "Số lượng sản phẩm phải từ 1 đến {max}",
        "cart.insufficientStock": "Chỉ còn {stock} sản phẩm trong kho",
        "product.notFound": "Không tìm thấy sản phẩm: {productId}",
        "product.invalidId": "Sản phẩm có mã không hợp lệ",
        "product.notForSale": "Sản phẩm hiện không được phép đặt mua",
        "product.noPrice": "Sản phẩm chưa có giá bán",
        "product.invalidPrice": "Giá sản phẩm không hợp lệ",
        "product.noVariants": "Sản phẩm không có biến thể",
        "product.variantNotFound": "Không tìm thấy biến thể sản phẩm",
        "productService.rejected": "Product Service từ chối yêu cầu với mã lỗi {status}",
        "productService.failed": "Product Service đang xảy ra lỗi",
        "productService.empty": "Product Service trả về dữ liệu rỗng",
        "productService.unreachable": "Không thể kết nối đến Product Service",
        "checkout.itemsNotInCart": "Một số sản phẩm đã chọn không có trong giỏ hàng",
        "checkout.cartChanged": "Giỏ hàng đã thay đổi, vui lòng kiểm tra lại",
        "checkout.keyTooLong": "Idempotency-Key tối đa {max} ký tự",
        "checkout.keyReused": "Idempotency-Key đã được dùng cho một yêu cầu khác",
        "order.notFound": "Không tìm thấy đơn hàng",
        "order.justUpdated": "Đơn hàng vừa được cập nhật, vui lòng thử lại",
        "order.cannotCancel": "Không thể hủy đơn ở trạng thái {status}",
        "order.invalidTransition": "Không thể chuyển trạng thái từ {current} sang {target}",
        "settings.notFound": "Chưa có cấu hình reconciliation nào được khởi tạo",
        "order.created": "Đơn hàng được tạo",
        "order.awaitingPayment": "Đã giữ hàng thành công, chờ thanh toán",
        "order.paymentCompleted": "Thanh toán thành công",
        "order.retriesExhausted": "Hệ thống tự hủy do vượt quá số lần thử xử lý saga tự động",
        "order.transferExpired": "Quá thời hạn chuyển khoản, đơn hàng tự động hủy",
        "saga.stockReserveRequested": "Đã gửi yêu cầu giữ hàng",
        "saga.stockReserved": "Đã giữ hàng thành công",
        "saga.stockReserveRejected": "Giữ hàng thất bại: {reason}",
        "saga.paymentRequested": "Đã gửi yêu cầu thanh toán",
        "saga.paymentCompleted": "Thanh toán thành công",
        "saga.latePayment": "Thanh toán thành công sau khi đơn đã bị hủy, sẽ hoàn tiền",
        "saga.paymentFailed": "Thanh toán thất bại: {reason}",
        "saga.stockReleaseRequested": "Đã gửi yêu cầu nhả hàng thành công",
        "saga.transferExpired": "{reason}, đã gửi yêu cầu nhả hàng",
        "saga.refundRequested": "Đã gửi yêu cầu hoàn tiền",
        "saga.refunded": "Đã hoàn tiền thành công",
        "saga.restockRequested": "Đã gửi yêu cầu hoàn kho",
        "saga.resent": "Đã gửi lại lệnh saga (lần thử {attempt})",
        "saga.retriesExhausted": "Đã hết {attempts} lần thử tự động, hệ thống đã tự hủy đơn và "
        "yêu cầu nhả hàng",
        "saga.retriesExhaustedDetail": "Đã hết {attempts} lần thử tự động",
        "saga.eventFailed": "Gửi sự kiện thất bại sau nhiều lần thử ({event})",
        "saga.eventStillRetrying": "Gửi sự kiện thất bại sau nhiều lần thử, hệ thống vẫn tiếp tục "
        "thử lại ({event})",
        "saga.deadLettered": "Message '{event}' bị chuyển vào dead-letter queue sau {count} lần "
        "redeliver",
        "reason.outOfStock": "Không đủ hàng trong kho",
        "reason.paymentFailed": "Thanh toán thất bại",
        "reason.orderCancelled": "Đơn hàng đã bị hủy",
        "reason.latePayment": "Thanh toán đến sau khi đơn hàng đã bị hủy",
        "reason.INSUFFICIENT_STOCK": "Không đủ hàng cho biến thể: {items}",
        "reason.PAYMENT_BELOW_MINIMUM": "Số tiền thanh toán dưới hạn mức tối thiểu "
        "(tối thiểu {minAmount} ₫)",
        "reason.PAYMENT_METHOD_NOT_SUPPORTED": "Phương thức thanh toán không được hỗ trợ: {method}",
        "reason.BANK_TRANSFER_DISABLED": "Cửa hàng chưa bật thanh toán chuyển khoản, vui lòng chọn "
        "phương thức khác",
        "stock.shortage": "{variantId} (yêu cầu {requested}, còn {available})",
        "stock.more": "và {count} biến thể khác",
    },
}


@dataclass(frozen=True)
class Message:
    """A message key with its parameters. A parameter may itself be a `Message`."""

    key: str
    params: Mapping[str, Any] = field(default_factory=dict)

    def text(self, language: Language | None = None) -> str:
        """The text in `language` (default: the language of the current request)."""
        language = language or language_var.get()
        prepare = _PREPARE_PARAMS.get(self.key)
        params = prepare(self.params, language) if prepare else self.params
        values = {
            name: value.text(language) if isinstance(value, Message) else value
            for name, value in params.items()
        }
        return MESSAGES[language][self.key].format(**values)


def translate(key: str, **params: Any) -> str:
    """Text of `key` in the language of the current request."""
    return Message(key, params).text()


def parse_accept_language(header: str | None) -> Language:
    """`vi` when the first language tag is `vi` or `vi-*`, otherwise `en`."""
    first_tag = (header or "").split(",")[0].split(";")[0].strip().lower()
    return "vi" if first_tag == "vi" or first_tag.startswith("vi-") else DEFAULT_LANGUAGE


def _shortage_params(params: Mapping[str, Any], language: Language) -> Mapping[str, Any]:
    shortages = [
        Message(
            "stock.shortage",
            {name: item[name] for name in ("variantId", "requested", "available")},
        ).text(language)
        for item in params["items"]
    ]
    # Set when the list was cut to fit its column (see `app/core/notes.py`).
    if params.get("more"):
        shortages.append(Message("stock.more", {"count": params["more"]}).text(language))
    return {"items": "; ".join(shortages)}


def _minimum_amount_params(params: Mapping[str, Any], language: Language) -> Mapping[str, Any]:
    amount = f"{round(params['minAmount']):,}"
    return {"minAmount": amount.replace(",", ".") if language == "vi" else amount}


_PREPARE_PARAMS = {
    "reason.INSUFFICIENT_STOCK": _shortage_params,
    "reason.PAYMENT_BELOW_MINIMUM": _minimum_amount_params,
}
