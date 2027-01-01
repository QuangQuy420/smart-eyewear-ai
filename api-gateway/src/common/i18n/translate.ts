import { getLanguage } from '../request-context';
import { Language } from './language';
import { MessageKey, messages } from './messages';

export type MessageParam = string | number | readonly string[];
export type MessageParams = Record<string, MessageParam>;

const LOCALES: Record<Language, string> = { en: 'en-US', vi: 'vi-VN' };

export function translate(
  language: Language,
  key: MessageKey,
  params: MessageParams = {},
): string {
  return messages[language][key].replace(
    /\{(\w+)\}/g,
    (placeholder, name: string) =>
      params[name] === undefined
        ? placeholder
        : formatParam(language, params[name]),
  );
}

/** Translates into the language of the current request (English outside a request). */
export function t(key: MessageKey, params?: MessageParams): string {
  return translate(getLanguage(), key, params);
}

/**
 * The response body of an exception whose text is chosen when the error is written:
 * `throw new NotFoundException(localized('some.key', { id }))`. `message` is the English
 * text, so it is also what `exception.message` and the logs show.
 */
export class LocalizedText {
  readonly message: string;

  constructor(
    readonly key: MessageKey,
    readonly params: MessageParams = {},
  ) {
    this.message = translate('en', key, params);
  }

  in(language: Language): string {
    return translate(language, this.key, this.params);
  }
}

export function localized(
  key: MessageKey,
  params?: MessageParams,
): LocalizedText {
  return new LocalizedText(key, params);
}

/** Text for an error raised by the framework itself (unknown route, unreadable body, ...). */
export function frameworkErrorText(
  language: Language,
  status: number,
  original: string,
): string {
  if (language === 'en') {
    return original;
  }
  const key = `http.${status}`;
  return translate(
    language,
    key in messages.en
      ? (key as MessageKey)
      : status >= 500
        ? 'http.500'
        : 'http.400',
  );
}

function formatParam(language: Language, value: MessageParam): string {
  if (typeof value === 'number') {
    return value.toLocaleString(LOCALES[language]);
  }
  if (typeof value === 'string') {
    return value;
  }
  return new Intl.ListFormat(LOCALES[language], { type: 'disjunction' }).format(
    value,
  );
}
