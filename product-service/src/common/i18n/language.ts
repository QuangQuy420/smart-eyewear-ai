export const LANGUAGE_HEADER = 'Accept-Language';

export const LANGUAGES = ['en', 'vi'] as const;
export type Language = (typeof LANGUAGES)[number];

/** `vi` when the first language tag of the header is `vi` or `vi-*`, otherwise `en`. */
export function parseLanguage(header: string | undefined): Language {
  const firstTag = (header ?? '').split(',')[0].split(';')[0].trim();
  return /^vi(-[a-z0-9]+)*$/i.test(firstTag) ? 'vi' : 'en';
}
