import { Language } from './language';
import { MessageKey, messages } from './messages';
import { MessageParams, translate } from './translate';

const PREFIX = 'i18n:';
const REASON_KEY_PREFIX = 'reason.';

/** Codes of `reasonCode` in `payment.failed` (`infra/contracts/order-checkout-saga.md`). */
export type PaymentFailureCode =
  | 'PAYMENT_BELOW_MINIMUM'
  | 'PAYMENT_METHOD_NOT_SUPPORTED'
  | 'BANK_TRANSFER_DISABLED';

/** The reason fields of `payment.failed`; code and params are absent for older rows. */
export interface FailureReason {
  /** English text. */
  reason: string;
  reasonCode?: string;
  reasonParams?: MessageParams;
}

/**
 * `failure_reason` holds a message key with its parameters, not a text, so that it can be read
 * in both languages and sent again with the same code.
 */
export function toStoredReason(
  code: PaymentFailureCode,
  params: MessageParams,
): string {
  return PREFIX + JSON.stringify({ key: REASON_KEY_PREFIX + code, params });
}

/** The reason as text. Rows without the prefix, or with an unknown key, are returned as stored. */
export function storedReasonText(stored: string, language: Language): string {
  const message = parse(stored);
  return message ? translate(language, message.key, message.params) : stored;
}

export function toFailureReason(stored: string): FailureReason {
  const message = parse(stored);
  if (!message) {
    return { reason: stored };
  }
  return {
    reason: translate('en', message.key, message.params),
    reasonCode: message.key.slice(REASON_KEY_PREFIX.length),
    reasonParams: message.params,
  };
}

function parse(
  stored: string,
): { key: MessageKey; params: MessageParams } | null {
  if (!stored.startsWith(PREFIX)) {
    return null;
  }
  try {
    const { key, params } = JSON.parse(stored.slice(PREFIX.length)) as {
      key: string;
      params?: MessageParams;
    };
    return key.startsWith(REASON_KEY_PREFIX) && key in messages.en
      ? { key: key as MessageKey, params: params ?? {} }
      : null;
  } catch {
    return null;
  }
}
