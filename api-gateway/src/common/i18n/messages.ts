import { Language } from './language';

/**
 * Texts the gateway itself sends to users. `{name}` is replaced by a parameter.
 * `http.<status>`: errors raised by the framework. `validation.<constraint>`: default text of
 * a class-validator decorator (`{first}` / `{second}` are the decorator's arguments).
 */
const en = {
  'error.internal': 'Something went wrong. Try again later.',
  'http.400': 'The request is not valid',
  'http.401': 'You need to sign in',
  'http.403': 'You do not have permission to do this',
  'http.404': 'Not found',
  'http.413': 'The uploaded data is too large',
  'http.415': 'This data format is not supported',
  'http.500': 'Something went wrong. Try again later.',

  'auth.tokenMissing': 'The access token is missing (bearer token)',
  'auth.tokenInvalid': 'The access token is not valid or has expired',
  'auth.sessionRevoked': 'Your session was ended. Sign in again.',
  'auth.forbidden': 'You do not have permission to do this',
  'rateLimit.exceeded': 'Too many requests. Wait a few minutes and try again.',

  'param.uuid': 'The id is not valid (it must be a UUID)',
  'param.pattern': 'The path parameter is not valid',
  'upload.missing': 'The file to upload is missing (field "file")',
  'upload.tooLarge': 'The file is larger than the limit of {maxMb} MB',

  'upstream.timeout': '{service} did not respond in time',
  'upstream.unavailable': 'Cannot connect to {service}',

  'validation.each': 'each value in {property}',
  'validation.isArray': '{property} must be an array',
  'validation.isIn': '{property} must be one of the following values: {first}',
  'validation.isInt': '{property} must be an integer number',
  'validation.isIso8601': '{property} must be a valid ISO 8601 date string',
  'validation.isString': '{property} must be a string',
  'validation.isUuid': '{property} must be a UUID',
  'validation.max': '{property} must not be greater than {first}',
  'validation.maxLength':
    '{property} must be shorter than or equal to {first} characters',
  'validation.min': '{property} must not be less than {first}',
  'validation.nestedValidation': '{property} must be an object or an array',
  'validation.whitelistValidation': 'property {property} should not exist',

  'field.date': '{property} must have the format YYYY-MM-DD',
  'field.durationMax': '{property} must not be greater than {first} ms',
  'field.durationNegative': '{property} must not be negative',
  'field.eventsMax': 'At most {first} events can be sent at once',
  'field.eventsMin': 'At least {first} event is required',
  'field.faceShape': '{property} is not valid',
  'field.modelVersion': '{property} is not a valid model version',
  'field.uuidV4': '{property} must be a UUID v4',
} as const;

export type MessageKey = keyof typeof en;

const vi: Record<MessageKey, string> = {
  'error.internal': 'Đã xảy ra lỗi hệ thống',
  'http.400': 'Yêu cầu không hợp lệ',
  'http.401': 'Bạn cần đăng nhập',
  'http.403': 'Không đủ quyền truy cập',
  'http.404': 'Không tìm thấy nội dung yêu cầu',
  'http.413': 'Dữ liệu gửi lên quá lớn',
  'http.415': 'Định dạng dữ liệu không được hỗ trợ',
  'http.500': 'Đã xảy ra lỗi hệ thống',

  'auth.tokenMissing': 'Thiếu token xác thực (bearer token)',
  'auth.tokenInvalid': 'Token không hợp lệ hoặc đã hết hạn',
  'auth.sessionRevoked':
    'Phiên đăng nhập đã bị thu hồi, vui lòng đăng nhập lại',
  'auth.forbidden': 'Không đủ quyền truy cập',
  'rateLimit.exceeded': 'Bạn thao tác quá nhanh, vui lòng thử lại sau ít phút',

  'param.uuid': 'Mã định danh không hợp lệ (phải là UUID)',
  'param.pattern': 'Tham số đường dẫn không hợp lệ',
  'upload.missing': 'Thiếu tệp tải lên (trường "file")',
  'upload.tooLarge': 'Tệp vượt quá dung lượng tối đa {maxMb} MB',

  'upstream.timeout': '{service} không phản hồi kịp thời',
  'upstream.unavailable': 'Không thể kết nối tới {service}',

  'validation.each': 'mỗi giá trị trong {property}',
  'validation.isArray': '{property} phải là một mảng',
  'validation.isIn': '{property} chỉ được là {first}',
  'validation.isInt': '{property} phải là số nguyên',
  'validation.isIso8601': '{property} phải là thời gian ISO-8601',
  'validation.isString': '{property} phải là chuỗi',
  'validation.isUuid': '{property} phải là UUID',
  'validation.max': '{property} tối đa là {first}',
  'validation.maxLength': '{property} tối đa {first} ký tự',
  'validation.min': '{property} tối thiểu là {first}',
  'validation.nestedValidation': '{property} phải là đối tượng hoặc mảng',
  'validation.whitelistValidation': 'Trường {property} không được hỗ trợ',

  'field.date': '{property} phải có dạng YYYY-MM-DD',
  'field.durationMax': '{property} tối đa {first} ms',
  'field.durationNegative': '{property} không được âm',
  'field.eventsMax': 'Tối đa {first} event mỗi lần gửi',
  'field.eventsMin': 'Cần ít nhất {first} event',
  'field.faceShape': '{property} không hợp lệ',
  'field.modelVersion': '{property} không đúng định dạng phiên bản mô hình',
  'field.uuidV4': '{property} phải là UUID v4',
};

export const messages: Record<Language, Record<MessageKey, string>> = {
  en,
  vi,
};
