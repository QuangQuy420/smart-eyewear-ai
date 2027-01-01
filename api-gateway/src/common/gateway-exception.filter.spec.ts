import {
  ArgumentsHost,
  HttpException,
  HttpStatus,
  NotFoundException,
  UnauthorizedException,
} from '@nestjs/common';
import { GatewayExceptionFilter } from './gateway-exception.filter';
import { localized } from './i18n/translate';

describe('GatewayExceptionFilter', () => {
  let filter: GatewayExceptionFilter;
  let response: { status: jest.Mock; json: jest.Mock };
  let request: { headers: Record<string, string> };
  let host: ArgumentsHost;

  beforeEach(() => {
    filter = new GatewayExceptionFilter();
    response = { status: jest.fn(), json: jest.fn() };
    response.status.mockReturnValue(response);
    request = { headers: {} };
    host = {
      switchToHttp: () => ({
        getRequest: () => request,
        getResponse: () => response,
      }),
    } as unknown as ArgumentsHost;
  });

  it.each([
    ['en-US,vi;q=0.9', 'The access token is not valid or has expired'],
    ['vi-VN,vi;q=0.9,en;q=0.8', 'Token không hợp lệ hoặc đã hết hạn'],
  ])('writes its own error in the language of "%s"', (header, message) => {
    request.headers['accept-language'] = header;

    filter.catch(
      new UnauthorizedException(localized('auth.tokenInvalid')),
      host,
    );

    expect(response.status).toHaveBeenCalledWith(HttpStatus.UNAUTHORIZED);
    expect(response.json).toHaveBeenCalledWith({
      success: false,
      message,
      error: { code: 'UNAUTHORIZED', details: null },
    });
  });

  it('gives framework errors a Vietnamese text and keeps the original in English', () => {
    const exception = new NotFoundException('Cannot GET /api/nothing');

    filter.catch(exception, host);
    request.headers['accept-language'] = 'vi';
    filter.catch(exception, host);

    const messages = response.json.mock.calls.map(([body]) => body.message);
    expect(messages).toEqual([
      'Cannot GET /api/nothing',
      'Không tìm thấy nội dung yêu cầu',
    ]);
  });

  it('passes an upstream error envelope through unchanged', () => {
    request.headers['accept-language'] = 'vi';
    const upstream = {
      success: false,
      message: 'The cart has changed',
      error: { code: 'CART_CHANGED', details: { variantIds: ['v1'] } },
    };

    filter.catch(new HttpException(upstream, HttpStatus.CONFLICT), host);

    expect(response.status).toHaveBeenCalledWith(HttpStatus.CONFLICT);
    expect(response.json).toHaveBeenCalledWith(upstream);
  });
});
