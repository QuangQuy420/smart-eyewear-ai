import { ArgumentsHost, HttpStatus, NotFoundException } from '@nestjs/common';
import { AllExceptionsFilter } from './all-exceptions.filter';
import { localized } from './i18n/translate';

describe('AllExceptionsFilter', () => {
  it.each([
    [undefined, 'No payment was found for order o-1'],
    ['vi-VN', 'Không tìm thấy thanh toán cho đơn hàng o-1'],
  ])('maps NotFoundException to a 404 envelope for %p', (language, message) => {
    const response = { status: jest.fn(), json: jest.fn() };
    response.status.mockReturnValue(response);
    const host = {
      switchToHttp: () => ({
        getRequest: () => ({ headers: { 'accept-language': language } }),
        getResponse: () => response,
      }),
    } as unknown as ArgumentsHost;

    new AllExceptionsFilter().catch(
      new NotFoundException(localized('payment.notFound', { orderId: 'o-1' })),
      host,
    );

    expect(response.status).toHaveBeenCalledWith(HttpStatus.NOT_FOUND);
    expect(response.json).toHaveBeenCalledWith({
      success: false,
      message,
      error: { code: 'NOT_FOUND', details: null },
    });
  });
});
