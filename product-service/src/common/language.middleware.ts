import { Injectable, NestMiddleware } from '@nestjs/common';
import { NextFunction, Request, Response } from 'express';
import { LANGUAGE_HEADER, parseLanguage } from './i18n/language';
import { requestContext } from './request-context';

/** Keeps the language of the request (`Accept-Language`, reduced to `en` or `vi`). */
@Injectable()
export class LanguageMiddleware implements NestMiddleware {
  use(req: Request, _res: Response, next: NextFunction): void {
    requestContext.run(
      { language: parseLanguage(req.header(LANGUAGE_HEADER)) },
      next,
    );
  }
}
