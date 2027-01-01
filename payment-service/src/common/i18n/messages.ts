import { Language } from './language';

/**
 * Texts this service sends to users. `{name}` is replaced by a parameter.
 * `http.<status>`: errors raised by the framework. `reason.<code>`: why a payment failed; the
 * code is also the `reasonCode` of `payment.failed`.
 */
const en = {
  success: 'Success',
  'error.internal': 'Something went wrong. Try again later.',
  'http.400': 'The request is not valid',
  'http.404': 'Not found',
  'http.413': 'The uploaded data is too large',
  'http.500': 'Something went wrong. Try again later.',
  'param.uuid': 'The id is not valid (it must be a UUID)',

  'payment.notFound': 'No payment was found for order {orderId}',
  'payment.noTransferInfo':
    'There is no bank transfer information for this order yet',
  'payment.noRefundPending': 'This order is not waiting for a refund',
  'payment.webhookSignature': 'The webhook signature is not valid',

  'reason.PAYMENT_BELOW_MINIMUM':
    'The payment amount is below the minimum (minimum {minAmount} VND)',
  'reason.PAYMENT_METHOD_NOT_SUPPORTED':
    'This payment method is not supported: {method}',
  'reason.BANK_TRANSFER_DISABLED':
    'The shop does not accept bank transfers yet. Choose another payment method.',
} as const;

export type MessageKey = keyof typeof en;

const vi: Record<MessageKey, string> = {
  success: 'Thành công',
  'error.internal': 'Đã xảy ra lỗi hệ thống',
  'http.400': 'Yêu cầu không hợp lệ',
  'http.404': 'Không tìm thấy nội dung yêu cầu',
  'http.413': 'Dữ liệu gửi lên quá lớn',
  'http.500': 'Đã xảy ra lỗi hệ thống',
  'param.uuid': 'Mã định danh không hợp lệ (phải là UUID)',

  'payment.notFound': 'Không tìm thấy thanh toán cho đơn hàng {orderId}',
  'payment.noTransferInfo': 'Chưa có thông tin chuyển khoản cho đơn này',
  'payment.noRefundPending': 'Đơn hàng này không chờ hoàn tiền',
  'payment.webhookSignature': 'Chữ ký webhook không hợp lệ',

  'reason.PAYMENT_BELOW_MINIMUM':
    'Số tiền thanh toán dưới hạn mức tối thiểu (tối thiểu {minAmount} ₫)',
  'reason.PAYMENT_METHOD_NOT_SUPPORTED':
    'Phương thức thanh toán không được hỗ trợ: {method}',
  'reason.BANK_TRANSFER_DISABLED':
    'Cửa hàng chưa bật thanh toán chuyển khoản, vui lòng chọn phương thức khác',
};

export const messages: Record<Language, Record<MessageKey, string>> = {
  en,
  vi,
};
