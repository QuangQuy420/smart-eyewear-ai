import { createTranslator } from "next-intl";
import { getClientLocale } from "./client-locale";
import { MESSAGES } from "./messages";

// Translator for code that runs outside React (e.g. the API client). Call it when the message is
// needed, not at module load, so it follows the current language.
export function getCommonTranslator() {
  const locale = getClientLocale();
  return createTranslator({ locale, messages: MESSAGES[locale], namespace: "common" });
}
