import { render, renderHook, type RenderOptions } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactElement, ReactNode } from "react";
import { DEFAULT_LOCALE, type Locale } from "@/i18n/config";
import { MESSAGES } from "@/i18n/messages";

export function intlWrapper(locale: Locale = DEFAULT_LOCALE) {
  return function IntlWrapper({ children }: { children: ReactNode }) {
    return (
      <NextIntlClientProvider
        locale={locale}
        messages={MESSAGES[locale]}
        timeZone="Asia/Ho_Chi_Minh"
      >
        {children}
      </NextIntlClientProvider>
    );
  };
}

type Options = Omit<RenderOptions, "wrapper"> & { locale?: Locale };

export function renderWithIntl(ui: ReactElement, { locale, ...options }: Options = {}) {
  return render(ui, { wrapper: intlWrapper(locale), ...options });
}

export function renderHookWithIntl<T>(callback: () => T, locale?: Locale) {
  return renderHook(callback, { wrapper: intlWrapper(locale) });
}
