"use client";

import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { saveClientLocale } from "@/i18n/client-locale";
import { LOCALES, toLocale } from "@/i18n/config";

export function LanguageSwitcher({ className = "" }: { className?: string }) {
  const t = useTranslations("common.language");
  const locale = useLocale();
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  function handleChange(value: string) {
    saveClientLocale(toLocale(value));
    // Re-renders the server layout with the new cookie, which swaps the messages.
    startTransition(() => router.refresh());
  }

  return (
    <select
      className={`language-switcher ${className}`.trim()}
      aria-label={t("label")}
      value={locale}
      disabled={pending}
      onChange={(event) => handleChange(event.target.value)}
    >
      {LOCALES.map((option) => (
        <option key={option} value={option}>
          {t(option)}
        </option>
      ))}
    </select>
  );
}
