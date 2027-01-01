import { HttpService } from '@nestjs/axios';
import { HttpStatus } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { AxiosError, AxiosResponse } from 'axios';
import { of, throwError } from 'rxjs';
import { RecommendationProxyService } from './recommendation-proxy.service';

describe('RecommendationProxyService', () => {
  let service: RecommendationProxyService;
  let httpService: { post: jest.Mock; get: jest.Mock };
  let configService: { get: jest.Mock };

  const RECOMMENDATION_SERVICE_URL = 'http://recommendation-service:8001';

  beforeEach(() => {
    httpService = { post: jest.fn(), get: jest.fn() };
    configService = {
      get: jest.fn().mockReturnValue({
        recommendationServiceUrl: RECOMMENDATION_SERVICE_URL,
        downstreamTimeoutMs: 5000,
      }),
    };

    service = new RecommendationProxyService(
      httpService as unknown as HttpService,
      configService as unknown as ConfigService,
    );
  });

  function axiosResponse<T>(data: T): AxiosResponse<T> {
    return {
      data,
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as never,
    };
  }

  describe('recommend', () => {
    const body = { faceShape: 'OVAL', limit: 8 };
    const envelope = {
      success: true,
      message: 'Success',
      data: { items: [{ productId: 'p1' }] },
    };

    it('forwards X-User-Id to POST /recommend when a user is present', async () => {
      httpService.post.mockReturnValue(of(axiosResponse(envelope)));

      const result = await service.recommend(body, 'user-1');

      expect(httpService.post).toHaveBeenCalledWith(
        `${RECOMMENDATION_SERVICE_URL}/recommend`,
        body,
        { headers: { 'X-User-Id': 'user-1' } },
      );
      expect(result).toEqual(envelope);
    });

    it('sends no X-User-Id header for a guest', async () => {
      httpService.post.mockReturnValue(of(axiosResponse(envelope)));

      await service.recommend(body);

      expect(httpService.post).toHaveBeenCalledWith(
        `${RECOMMENDATION_SERVICE_URL}/recommend`,
        body,
        undefined,
      );
    });
  });

  describe('chat', () => {
    const body = {
      messages: [{ role: 'user', content: 'Which glasses suit a round face?' }],
    };

    it('forwards the body to POST /chat with a 30 s timeout and returns the downstream data', async () => {
      const envelope = {
        success: true,
        message: 'Success',
        data: { reply: 'Try a square frame.', products: [{ id: 'p1' }] },
      };
      httpService.post.mockReturnValue(of(axiosResponse(envelope)));

      const result = await service.chat(body);

      expect(httpService.post).toHaveBeenCalledWith(
        `${RECOMMENDATION_SERVICE_URL}/chat`,
        body,
        { timeout: 30000 },
      );
      expect(result).toEqual(envelope);
    });

    it('maps a downstream timeout to 504 Gateway Timeout', async () => {
      const axiosError = {
        isAxiosError: true,
        code: 'ECONNABORTED',
        message: 'timeout of 30000ms exceeded',
      } as AxiosError;
      httpService.post.mockReturnValue(throwError(() => axiosError));

      await expect(service.chat(body)).rejects.toMatchObject({
        status: HttpStatus.GATEWAY_TIMEOUT,
        message: 'recommendation-service did not respond in time',
      });
    });
  });

  describe('forYou', () => {
    it('forwards X-User-Id + query to GET /recommendations/for-you and returns the body unchanged', async () => {
      const envelope = {
        success: true,
        message: 'Success',
        data: { items: [{ productId: 'p2' }] },
      };
      httpService.get.mockReturnValue(of(axiosResponse(envelope)));
      const query = { limit: '12' };

      const result = await service.forYou('user-1', query);

      expect(httpService.get).toHaveBeenCalledWith(
        `${RECOMMENDATION_SERVICE_URL}/recommendations/for-you`,
        { headers: { 'X-User-Id': 'user-1' }, params: query },
      );
      expect(result).toEqual(envelope);
    });

    it('passes through a downstream error envelope as an HttpException with the same status', async () => {
      const envelope = {
        success: false,
        message: 'The user id is missing',
        error: { code: 'BAD_REQUEST', details: null },
      };
      const axiosError = {
        isAxiosError: true,
        message: 'Request failed with status code 400',
        response: { status: 400, data: envelope },
      } as AxiosError;
      httpService.get.mockReturnValue(throwError(() => axiosError));

      await expect(service.forYou('user-1', {})).rejects.toMatchObject({
        status: HttpStatus.BAD_REQUEST,
        response: envelope,
      });
    });
  });
});
