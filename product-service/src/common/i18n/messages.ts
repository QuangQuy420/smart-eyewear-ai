import { Language } from './language';

/**
 * Texts this service sends to users. `{name}` is replaced by a parameter.
 * `http.<status>`: errors raised by the framework. `validation.<constraint>`: default text of
 * a class-validator decorator (`{first}` / `{second}` are the decorator's arguments).
 */
const en = {
  success: 'Success',
  'error.internal': 'Something went wrong. Try again later.',
  'http.400': 'The request is not valid',
  'http.404': 'Not found',
  'http.413': 'The uploaded data is too large',
  'http.415': 'This data format is not supported',
  'http.500': 'Something went wrong. Try again later.',
  'auth.required': 'You need to sign in',
  'param.uuid': 'The id is not valid (it must be a UUID)',

  'product.notFound': 'Product {id} was not found',
  'product.categoryMissing': 'categoryId {id} does not exist',
  'product.brandMissing': 'brandId {id} does not exist',
  'product.nameEmpty': 'The product name must not be empty',
  'product.nameWithoutLetter':
    'The product name must have at least one letter or digit',
  'product.createdAtSameTime':
    'A product with the same name was just created. Try again.',
  'product.basePriceMax': 'The base price must not be greater than {first}',
  'product.materialType': 'The material type is not valid',
  'product.lensWidthInteger': 'The lens width must be a whole number (mm)',
  'product.lensWidthRange': 'The lens width must be from 40 to 65 mm',
  'product.bridgeWidthInteger': 'The bridge width must be a whole number (mm)',
  'product.bridgeWidthRange': 'The bridge width must be from 12 to 26 mm',
  'product.templeLengthInteger':
    'The temple length must be a whole number (mm)',
  'product.templeLengthRange': 'The temple length must be from 120 to 160 mm',
  'product.frameWidthInteger': 'The frame width must be a whole number (mm)',
  'product.frameWidthRange': 'The frame width must be from 110 to 160 mm',

  'brand.notFound': 'The brand was not found.',
  'brand.nameTaken': 'This brand name already exists.',
  'brand.inUse':
    'Cannot delete the brand because products still use it. Move or delete those products first.',
  'category.notFound': 'The category was not found.',
  'category.inUse':
    'Cannot delete the category because products still use it. Move or delete those products first.',

  'variant.notFound': 'Variant {id} of product {productId} was not found',
  'variant.duplicate':
    'The product already has a variant with color "{color}" and size "{size}"',
  'variant.createdAtSameTime':
    'The variant clashes with data that was just created. Try again.',
  'variant.inUse':
    'Cannot delete the variant because an order still holds its stock. Try again after the order is processed.',
  'variant.extraPriceMax': 'The extra price must not be greater than {first}',
  'variant.stockMax': 'The stock must not be greater than {first}',

  'image.fileMissing': 'A file is required',
  'image.fileType': 'The file must be one of these types: {types}',
  'image.fileTooLarge': 'The file must be at most {maxMb} MB',
  'image.kind': 'The image type is not valid',
  'image.thumbnailTrue': 'isThumbnail must be true',
  'image.notFound': 'Image {id} of product {productId} was not found',
  'image.productLimit': 'The product already has the maximum of {max} images',
  'image.variantLimit': 'The variant already has the maximum of {max} images',
  'image.tryOnNotPng':
    'The try-on image must be a PNG with a transparent background',
  'image.tryOnConflict':
    'The try-on image is being updated by someone else. Try again.',
  'image.variantMissing': 'ProductImage.variantId {id} does not exist',
  'image.variantOfOtherProduct':
    'ProductImage.variantId {id} belongs to product {ownerId}, not {productId}',

  'review.notFound': 'Review {id} was not found',
  'review.alreadyReviewed': 'You have already reviewed this product',
  'review.notPurchased': 'Buy this product before you review it',
  'review.noneYet': 'You have not reviewed this product yet',
  'review.hidden':
    'An administrator hid your review, so you cannot edit or delete it',
  'review.purchaseCheckUnavailable':
    'Cannot check your purchase history. Try again later.',

  'validation.each': 'each value in {property}',
  'validation.arrayUnique': "All {property}'s elements must be unique",
  'validation.isArray': '{property} must be an array',
  'validation.isBoolean': '{property} must be a boolean value',
  'validation.isEnum':
    '{property} must be one of the following values: {second}',
  'validation.isIn': '{property} must be one of the following values: {first}',
  'validation.isInt': '{property} must be an integer number',
  'validation.isNotEmpty': '{property} should not be empty',
  'validation.isNumber': '{property} must be a number',
  'validation.isPositive': '{property} must be a positive number',
  'validation.isString': '{property} must be a string',
  'validation.isUrl': '{property} must be a URL address',
  'validation.isUuid': '{property} must be a UUID',
  'validation.matches': '{property} does not have the right format',
  'validation.max': '{property} must not be greater than {first}',
  'validation.maxLength':
    '{property} must be shorter than or equal to {first} characters',
  'validation.min': '{property} must not be less than {first}',
  'validation.whitelistValidation': 'property {property} should not exist',
} as const;

export type MessageKey = keyof typeof en;

const vi: Record<MessageKey, string> = {
  success: 'Thành công',
  'error.internal': 'Đã xảy ra lỗi hệ thống',
  'http.400': 'Yêu cầu không hợp lệ',
  'http.404': 'Không tìm thấy nội dung yêu cầu',
  'http.413': 'Dữ liệu gửi lên quá lớn',
  'http.415': 'Định dạng dữ liệu không được hỗ trợ',
  'http.500': 'Đã xảy ra lỗi hệ thống',
  'auth.required': 'Bạn cần đăng nhập',
  'param.uuid': 'Mã định danh không hợp lệ (phải là UUID)',

  'product.notFound': 'Không tìm thấy sản phẩm {id}',
  'product.categoryMissing': 'categoryId {id} không tồn tại',
  'product.brandMissing': 'brandId {id} không tồn tại',
  'product.nameEmpty': 'Tên sản phẩm không được để trống',
  'product.nameWithoutLetter':
    'Tên sản phẩm phải có ít nhất một chữ cái hoặc chữ số',
  'product.createdAtSameTime':
    'Sản phẩm trùng tên vừa được tạo cùng lúc, vui lòng thử lại.',
  'product.basePriceMax': 'Giá gốc không được vượt quá {first}',
  'product.materialType': 'Loại chất liệu không hợp lệ',
  'product.lensWidthInteger': 'Chiều rộng tròng phải là số nguyên (mm)',
  'product.lensWidthRange': 'Chiều rộng tròng phải từ 40 đến 65 mm',
  'product.bridgeWidthInteger': 'Chiều rộng cầu mũi phải là số nguyên (mm)',
  'product.bridgeWidthRange': 'Chiều rộng cầu mũi phải từ 12 đến 26 mm',
  'product.templeLengthInteger': 'Chiều dài càng kính phải là số nguyên (mm)',
  'product.templeLengthRange': 'Chiều dài càng kính phải từ 120 đến 160 mm',
  'product.frameWidthInteger': 'Tổng chiều ngang gọng phải là số nguyên (mm)',
  'product.frameWidthRange': 'Tổng chiều ngang gọng phải từ 110 đến 160 mm',

  'brand.notFound': 'Không tìm thấy thương hiệu.',
  'brand.nameTaken': 'Tên thương hiệu đã tồn tại.',
  'brand.inUse':
    'Không thể xoá thương hiệu vì vẫn còn sản phẩm đang sử dụng. Vui lòng chuyển hoặc xoá sản phẩm trước.',
  'category.notFound': 'Không tìm thấy danh mục.',
  'category.inUse':
    'Không thể xoá danh mục vì vẫn còn sản phẩm đang sử dụng. Vui lòng chuyển hoặc xoá sản phẩm trước.',

  'variant.notFound': 'Không tìm thấy phiên bản {id} của sản phẩm {productId}',
  'variant.duplicate':
    'Sản phẩm đã có phiên bản màu "{color}", kích thước "{size}"',
  'variant.createdAtSameTime':
    'Phiên bản bị trùng với dữ liệu vừa được tạo cùng lúc, vui lòng thử lại.',
  'variant.inUse':
    'Không thể xoá phiên bản vì đang có đơn hàng giữ hàng. Vui lòng thử lại sau khi đơn được xử lý.',
  'variant.extraPriceMax': 'Giá cộng thêm không được vượt quá {first}',
  'variant.stockMax': 'Tồn kho không được vượt quá {first}',

  'image.fileMissing': 'Cần có tệp tin',
  'image.fileType': 'Tệp phải là 1 trong các định dạng: {types}',
  'image.fileTooLarge': 'Tệp phải nhỏ hơn hoặc bằng {maxMb} MB',
  'image.kind': 'Loại ảnh không hợp lệ',
  'image.thumbnailTrue': 'isThumbnail phải là true',
  'image.notFound': 'Không tìm thấy ảnh {id} của sản phẩm {productId}',
  'image.productLimit': 'Sản phẩm đã đạt giới hạn tối đa {max} ảnh',
  'image.variantLimit': 'Phiên bản đã đạt giới hạn tối đa {max} ảnh',
  'image.tryOnNotPng': 'Ảnh thử kính phải là PNG nền trong suốt',
  'image.tryOnConflict':
    'Ảnh thử kính đang được cập nhật đồng thời, vui lòng thử lại',
  'image.variantMissing': 'ProductImage.variantId {id} không tồn tại',
  'image.variantOfOtherProduct':
    'ProductImage.variantId {id} thuộc về sản phẩm {ownerId}, không phải {productId}',

  'review.notFound': 'Không tìm thấy đánh giá {id}',
  'review.alreadyReviewed': 'Bạn đã đánh giá sản phẩm này',
  'review.notPurchased': 'Bạn cần mua sản phẩm này trước khi đánh giá',
  'review.noneYet': 'Bạn chưa đánh giá sản phẩm này',
  'review.hidden':
    'Đánh giá của bạn đã bị ẩn bởi quản trị viên nên không thể sửa hoặc xoá',
  'review.purchaseCheckUnavailable':
    'Không thể xác minh lịch sử mua hàng, vui lòng thử lại sau',

  'validation.each': 'mỗi giá trị trong {property}',
  'validation.arrayUnique': '{property} không được có phần tử trùng nhau',
  'validation.isArray': '{property} phải là một mảng',
  'validation.isBoolean': '{property} phải là true hoặc false',
  'validation.isEnum': '{property} chỉ được là {second}',
  'validation.isIn': '{property} chỉ được là {first}',
  'validation.isInt': '{property} phải là số nguyên',
  'validation.isNotEmpty': '{property} không được để trống',
  'validation.isNumber': '{property} phải là số',
  'validation.isPositive': '{property} phải là số dương',
  'validation.isString': '{property} phải là chuỗi',
  'validation.isUrl': '{property} phải là một đường dẫn URL',
  'validation.isUuid': '{property} phải là UUID',
  'validation.matches': '{property} không đúng định dạng',
  'validation.max': '{property} tối đa là {first}',
  'validation.maxLength': '{property} tối đa {first} ký tự',
  'validation.min': '{property} tối thiểu là {first}',
  'validation.whitelistValidation': 'Trường {property} không được hỗ trợ',
};

export const messages: Record<Language, Record<MessageKey, string>> = {
  en,
  vi,
};
