export const LOCALES = ["en", "vi"] as const;
export type Locale = (typeof LOCALES)[number];

export const DEFAULT_LOCALE: Locale = "en";

// Plain (not httpOnly) cookie: the server reads it to render, the browser reads it to send
// `Accept-Language` and writes it when the user switches language.
export const LOCALE_COOKIE = "NEXT_LOCALE";

export function toLocale(value: string | null | undefined): Locale {
  return LOCALES.find((locale) => locale === value) ?? DEFAULT_LOCALE;
}

// BCP 47 tags for Intl formatting.
export const INTL_TAGS: Record<Locale, string> = { en: "en-US", vi: "vi-VN" };
