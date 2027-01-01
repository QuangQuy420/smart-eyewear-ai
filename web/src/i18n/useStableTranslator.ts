import { createTranslator, useLocale } from "next-intl";
import { useMemo } from "react";
import { MESSAGES } from "./messages";

// Translator for effects and callbacks, with full keys ("shop.cart.loadFailed"). Its identity
// changes only with the language, while the `t` of `useTranslations` also changes each time the
// server layout renders again (router.refresh()). An effect that depends on it therefore loads its
// data again in the new language, and only then.
export function useStableTranslator() {
  const locale = useLocale();
  return useMemo(() => createTranslator({ locale, messages: MESSAGES[locale] }), [locale]);
}

export type StableTranslator = ReturnType<typeof useStableTranslator>;
