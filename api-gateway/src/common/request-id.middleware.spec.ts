import { Request, Response } from 'express';
import { getLanguage, getRequestId } from './request-context';
import { RequestIdMiddleware } from './request-id.middleware';

describe('RequestIdMiddleware', () => {
  const UUID_PATTERN =
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
  let middleware: RequestIdMiddleware;

  function run(incoming?: string, acceptLanguage?: string) {
    const req = {
      method: 'GET',
      originalUrl: '/api/products',
      header: (name: string) =>
        name === 'Accept-Language' ? acceptLanguage : incoming,
    } as unknown as Request;
    const res = {
      setHeader: jest.fn(),
      vary: jest.fn(),
      on: jest.fn(),
    } as unknown as Response;
    let idInsideNext: string | undefined;
    let languageInsideNext: string | undefined;
    const next = jest.fn(() => {
      idInsideNext = getRequestId();
      languageInsideNext = getLanguage();
    });

    middleware.use(req, res, next);

    return { res, next, idInsideNext, languageInsideNext };
  }

  beforeEach(() => {
    middleware = new RequestIdMiddleware();
  });

  it('keeps a valid incoming X-Request-Id, sets it on the response and in the request context', () => {
    const { res, next, idInsideNext } = run('client-req-12345');

    expect(res.setHeader).toHaveBeenCalledWith('X-Request-Id', 'client-req-12345');
    expect(next).toHaveBeenCalledTimes(1);
    expect(idInsideNext).toBe('client-req-12345');
  });

  it('replaces an invalid incoming id with a new UUID', () => {
    const { res, idInsideNext } = run('bad id; DROP');

    const [[header, value]] = (res.setHeader as jest.Mock).mock.calls;
    expect(header).toBe('X-Request-Id');
    expect(value).toMatch(UUID_PATTERN);
    expect(idInsideNext).toBe(value);
  });

  it('keeps the normalized language in the request context and varies caches by it', () => {
    const { res, languageInsideNext } = run(undefined, 'vi-VN,en;q=0.5');

    expect(languageInsideNext).toBe('vi');
    expect(res.vary).toHaveBeenCalledWith('Accept-Language');
  });
});
