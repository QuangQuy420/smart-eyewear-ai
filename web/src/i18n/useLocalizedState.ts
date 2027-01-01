import { useLocale } from "next-intl";
import { useCallback, useState } from "react";

// State for text that cannot be translated afterwards: messages from the server and messages built
// when something happened. It falls back to `initial` when the language changes, so the page never
// shows text in the previous language.
export function useLocalizedState<T>(initial: T): [T, (value: T) => void] {
  const locale = useLocale();
  const [entry, setEntry] = useState({ locale, value: initial });
  const setValue = useCallback((value: T) => setEntry({ locale, value }), [locale]);
  return [entry.locale === locale ? entry.value : initial, setValue];
}
