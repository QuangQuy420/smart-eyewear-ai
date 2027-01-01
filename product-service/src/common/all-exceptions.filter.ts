import {
  ArgumentsHost,
  Catch,
  ExceptionFilter,
  HttpException,
  HttpStatus,
  Logger,
} from '@nestjs/common';
import { Request, Response } from 'express';
import { ApiErrorResponse } from './api-response';
import { Language, parseLanguage } from './i18n/language';
import { frameworkErrorText, LocalizedText, translate } from './i18n/translate';

const ERROR_CODE_BY_STATUS: Partial<Record<number, string>> = {
  [HttpStatus.BAD_REQUEST]: 'BAD_REQUEST',
  [HttpStatus.UNAUTHORIZED]: 'UNAUTHORIZED',
  [HttpStatus.FORBIDDEN]: 'FORBIDDEN',
  [HttpStatus.NOT_FOUND]: 'NOT_FOUND',
  [HttpStatus.CONFLICT]: 'CONFLICT',
  [HttpStatus.INTERNAL_SERVER_ERROR]: 'INTERNAL_ERROR',
  [HttpStatus.BAD_GATEWAY]: 'EXTERNAL_SERVICE_ERROR',
  [HttpStatus.SERVICE_UNAVAILABLE]: 'SERVICE_UNAVAILABLE',
  [HttpStatus.GATEWAY_TIMEOUT]: 'GATEWAY_TIMEOUT',
};

/**
 * Turns every thrown error into `{ success:false, message, error:{code, details} }`, in the
 * language of the request.
 * `ValidationPipe` failures (array `message`) become `VALIDATION_FAILED`; non-HTTP
 * errors become a 500 `INTERNAL_ERROR` without leaking internals.
 */
@Catch()
export class AllExceptionsFilter implements ExceptionFilter {
  private readonly logger = new Logger(AllExceptionsFilter.name);

  catch(exception: unknown, host: ArgumentsHost): void {
    const http = host.switchToHttp();
    const response = http.getResponse<Response>();
    // Read from the header, not the request context: errors raised before the middleware
    // runs (an unreadable body) have no context.
    const language = parseLanguage(
      http.getRequest<Request>().headers['accept-language'],
    );
    const status =
      exception instanceof HttpException
        ? exception.getStatus()
        : HttpStatus.INTERNAL_SERVER_ERROR;

    if (!(exception instanceof HttpException)) {
      this.logger.error(
        exception instanceof Error ? exception.message : String(exception),
        exception instanceof Error ? exception.stack : undefined,
      );
    }

    response.status(status).json(this.toBody(exception, status, language));
  }

  private toBody(
    exception: unknown,
    status: number,
    language: Language,
  ): ApiErrorResponse {
    const code = this.codeFor(status);
    if (!(exception instanceof HttpException)) {
      return {
        success: false,
        message: translate(language, 'error.internal'),
        error: { code, details: null },
      };
    }

    const body = exception.getResponse();
    if (body instanceof LocalizedText) {
      return {
        success: false,
        message: body.in(language),
        error: { code, details: null },
      };
    }

    const message =
      typeof body === 'string' ? body : (body as { message?: unknown }).message;

    if (Array.isArray(message)) {
      return {
        success: false,
        message: String(message[0] ?? exception.message),
        error: { code: 'VALIDATION_FAILED', details: message },
      };
    }

    return {
      success: false,
      message: frameworkErrorText(
        language,
        status,
        typeof message === 'string' ? message : exception.message,
      ),
      error: { code, details: null },
    };
  }

  private codeFor(status: number): string {
    return (
      ERROR_CODE_BY_STATUS[status] ?? HttpStatus[status] ?? 'INTERNAL_ERROR'
    );
  }
}
