import { BadRequestException, ParseUUIDPipe } from '@nestjs/common';
import { localized } from './i18n/translate';

/** `ParseUUIDPipe` with a localized 400 message. */
export const UuidPipe = new ParseUUIDPipe({
  exceptionFactory: () => new BadRequestException(localized('param.uuid')),
});
