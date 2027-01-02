import { useLocale } from "next-intl";
import { useMemo } from "react";
import { INTL_TAGS, type Locale } from "./config";

const SHOP_TIME_ZONE = "Asia/Ho_Chi_Minh";

export function createFormatters(locale: Locale) {
  const tag = INTL_TAGS[locale];
  return {
    price: (amountVnd: number) =>
      new Intl.NumberFormat(tag, { style: "currency", currency: "VND" }).format(amountVnd),
    // US dollars. Amounts below $1 keep two significant digits, because one AI call costs far less
    // than a cent: $0.02, $0.00039.
    usd: (amount: number) => {
      const digits = amount > 0 && amount < 1 ? 1 - Math.floor(Math.log10(amount)) : 2;
      return new Intl.NumberFormat(tag, {
        style: "currency",
        currency: "USD",
        minimumFractionDigits: 2,
        maximumFractionDigits: Math.min(Math.max(digits, 2), 8),
      }).format(amount);
    },
    number: (value: number, options?: Intl.NumberFormatOptions) =>
      value.toLocaleString(tag, options),
    percent: (ratio: number, maximumFractionDigits = 1) =>
      ratio.toLocaleString(tag, { style: "percent", maximumFractionDigits }),
    date: (value: string | Date, options?: Intl.DateTimeFormatOptions) =>
      new Date(value).toLocaleDateString(tag, options),
    dateTime: (value: string | Date, options?: Intl.DateTimeFormatOptions) =>
      new Date(value).toLocaleString(tag, options),
    // "yyyy-MM-dd" is already a calendar day in Vietnam. Formatting it as UTC keeps that day
    // whatever the browser's own time zone is.
    isoDay: (isoDate: string) => {
      const day = new Date(`${isoDate}T00:00:00Z`);
      if (Number.isNaN(day.getTime())) return isoDate;
      return day.toLocaleDateString(tag, {
        timeZone: "UTC",
        year: "numeric",
        month: locale === "vi" ? "2-digit" : "short",
        day: "2-digit",
      });
    },
    // For values the server stores with a zone and the page must show in shop time.
    shopDateTime: (value: string | Date) =>
      new Date(value).toLocaleString(tag, { timeZone: SHOP_TIME_ZONE }),
  };
}

export type Formatters = ReturnType<typeof createFormatters>;

export function useFormatters(): Formatters {
  const locale = useLocale();
  return useMemo(() => createFormatters(locale), [locale]);
}
