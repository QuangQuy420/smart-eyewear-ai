import { HttpService } from '@nestjs/axios';
import { Test } from '@nestjs/testing';
import { InternalAxiosRequestConfig } from 'axios';
import { firstValueFrom } from 'rxjs';
import { AppConfigModule } from '../config/app-config.module';
import { RequestContext, requestContext } from './request-context';
import { SharedHttpModule } from './shared-http.module';

describe('SharedHttpModule', () => {
  it('sends the request id and the normalized language on every downstream call', async () => {
    const moduleRef = await Test.createTestingModule({
      imports: [AppConfigModule, SharedHttpModule],
    }).compile();
    await moduleRef.init();
    const http = moduleRef.get(HttpService, { strict: false });
    http.axiosRef.defaults.adapter = async (config: InternalAxiosRequestConfig) => ({
      data: config.headers.toJSON(),
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    });
    const call = () => firstValueFrom(http.get('http://product-service/products'));
    const context: RequestContext = { requestId: 'req-12345678', language: 'vi' };

    const insideRequest = await requestContext.run(context, call);
    const outsideRequest = await call();

    expect(insideRequest.data).toMatchObject({
      'X-Request-Id': 'req-12345678',
      'Accept-Language': 'vi',
    });
    expect(outsideRequest.data).toMatchObject({ 'Accept-Language': 'en' });
    await moduleRef.close();
  });
});
