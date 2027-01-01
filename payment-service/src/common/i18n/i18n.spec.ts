import { parseLanguage } from './language';
import { messages } from './messages';
import {
  storedReasonText,
  toFailureReason,
  toStoredReason,
} from './stored-reason';
import { translate } from './translate';

const placeholders = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();

describe('message catalog', () => {
  it('has the same keys and placeholders in English and Vietnamese', () => {
    expect(Object.keys(messages.vi).sort()).toEqual(
      Object.keys(messages.en).sort(),
    );
    for (const [key, text] of Object.entries(messages.en)) {
      const vi = messages.vi[key as keyof typeof messages.vi];
      expect([key, placeholders(vi)]).toEqual([key, placeholders(text)]);
    }
  });

  it('formats numbers for the language', () => {
    const params = { minAmount: 1_000_000 };

    expect(translate('en', 'reason.PAYMENT_BELOW_MINIMUM', params)).toBe(
      'The payment amount is below the minimum (minimum 1,000,000 VND)',
    );
    expect(translate('vi', 'reason.PAYMENT_BELOW_MINIMUM', params)).toBe(
      'Số tiền thanh toán dưới hạn mức tối thiểu (tối thiểu 1.000.000 ₫)',
    );
  });
});

describe('stored failure reason', () => {
  const stored = toStoredReason('PAYMENT_METHOD_NOT_SUPPORTED', {
    method: 'COD',
  });

  it('is read in the language of the reader and keeps its code', () => {
    expect(storedReasonText(stored, 'vi')).toBe(
      'Phương thức thanh toán không được hỗ trợ: COD',
    );
    expect(toFailureReason(stored)).toEqual({
      reason: 'This payment method is not supported: COD',
      reasonCode: 'PAYMENT_METHOD_NOT_SUPPORTED',
      reasonParams: { method: 'COD' },
    });
  });

  it.each([
    'typed by a person',
    'i18n:{"key":"reason.UNKNOWN","params":{}}',
    'i18n:not json',
  ])('returns %p unchanged, without a code', (text) => {
    expect(storedReasonText(text, 'vi')).toBe(text);
    expect(toFailureReason(text)).toEqual({ reason: text });
  });
});

describe('parseLanguage', () => {
  it.each([
    ['vi', 'vi'],
    ['vi-VN,vi;q=0.9,en;q=0.8', 'vi'],
    ['VI;q=0.5', 'vi'],
    ['en-US,vi;q=0.9', 'en'],
    ['vietnamese', 'en'],
    ['fr', 'en'],
    ['', 'en'],
    [undefined, 'en'],
  ])('reads %p as %s', (header, language) => {
    expect(parseLanguage(header)).toBe(language);
  });
});
