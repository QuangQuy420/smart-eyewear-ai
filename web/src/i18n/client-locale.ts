import { LOCALE_COOKIE, toLocale, type Locale } from "./config";

// The current language outside React (API client, hooks that build messages in callbacks).
// Components use `useLocale()` from next-intl instead.
export function getClientLocale(): Locale {
  if (typeof document === "undefined") return toLocale(null);
  const match = document.cookie.match(new RegExp(`(?:^|;\\s*)${LOCALE_COOKIE}=([^;]+)`));
  return toLocale(match?.[1]);
}

const ONE_YEAR_SECONDS = 60 * 60 * 24 * 365;

export function saveClientLocale(locale: Locale): void {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=${ONE_YEAR_SECONDS}; samesite=lax`;
}
