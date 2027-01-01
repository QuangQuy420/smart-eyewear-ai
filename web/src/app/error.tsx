"use client";

import { useTranslations } from "next-intl";
import { ErrorState } from "@/components/common/ErrorState";

// Route-level fallback for errors that escape a page's own loading/error handling
// (a render error; failed fetches are shown inline by each page).
export default function Error({ reset }: { error: Error; reset: () => void }) {
  const t = useTranslations("common");

  return (
    <div>
      <ErrorState message={t("errors.unexpected")} />
      <button type="button" onClick={reset}>
        {t("actions.retry")}
      </button>
    </div>
  );
}
