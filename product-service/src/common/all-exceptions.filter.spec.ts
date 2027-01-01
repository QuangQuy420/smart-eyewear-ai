import {
  ArgumentsHost,
  BadRequestException,
  NotFoundException,
} from '@nestjs/common';
import { AllExceptionsFilter } from './all-exceptions.filter';
import { localized } from './i18n/translate';

function makeHost(language?: string) {
  const json = jest.fn();
  const status = jest.fn().mockReturnValue({ json });
  const host = {
    switchToHttp: () => ({
      getRequest: () => ({ headers: { 'accept-language': language } }),
      getResponse: () => ({ status }),
    }),
  } as unknown as ArgumentsHost;
  return { host, status, json };
}

describe('AllExceptionsFilter', () => {
  const filter = new AllExceptionsFilter();

  it.each([
    [undefined, 'Product p-1 was not found'],
    ['vi-VN,vi;q=0.9', 'Không tìm thấy sản phẩm p-1'],
  ])('maps NotFoundException to a 404 envelope for %p', (language, message) => {
    const { host, status, json } = makeHost(language);

    filter.catch(
      new NotFoundException(localized('product.notFound', { id: 'p-1' })),
      host,
    );

    expect(status).toHaveBeenCalledWith(404);
    expect(json).toHaveBeenCalledWith({
      success: false,
      message,
      error: { code: 'NOT_FOUND', details: null },
    });
  });

  it('maps ValidationPipe array messages to a 400 VALIDATION_FAILED envelope', () => {
    const { host, status, json } = makeHost();
    const messages = [
      'page must not be less than 1',
      'limit must not be greater than 100',
    ];

    filter.catch(new BadRequestException(messages), host);

    expect(status).toHaveBeenCalledWith(400);
    expect(json).toHaveBeenCalledWith({
      success: false,
      message: 'page must not be less than 1',
      error: { code: 'VALIDATION_FAILED', details: messages },
    });
  });
});
