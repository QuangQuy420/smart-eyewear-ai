import { HttpException, HttpStatus, Injectable } from '@nestjs/common';
import { ThrottlerGuard } from '@nestjs/throttler';
import { localized } from '../common/i18n/translate';

/** `ThrottlerGuard` whose 429 message follows the language of the request. */
@Injectable()
export class LocalizedThrottlerGuard extends ThrottlerGuard {
  protected override throwThrottlingException(): Promise<void> {
    throw new HttpException(
      localized('rateLimit.exceeded'),
      HttpStatus.TOO_MANY_REQUESTS,
    );
  }
}
