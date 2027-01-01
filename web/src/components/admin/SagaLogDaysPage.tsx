"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, getSagaLogDays } from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { usePageParam } from "@/hooks/usePageParam";
import { getAccessToken } from "@/lib/auth/session";
import { useFormatters } from "@/i18n/useFormatters";
import type { SagaLogDay } from "@/types/saga-log";

const PAGE_SIZE = 20;

// Order processing log, day list: one row per day that has at least one saga-log entry, most
// recent first (the order order-service returns). Days with at least one WARN-level entry
// (`hasWarning`) are highlighted so an operator immediately sees which days need attention.
export function SagaLogDaysPage() {
  const t = useTranslations("admin");
  const format = useFormatters();
  const [days, setDays] = useState<SagaLogDay[]>([]);
  const [page, setPage] = usePageParam();
  const [totalPages, setTotalPages] = useState(1);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      const token = getAccessToken();
      if (!token) {
        if (!cancelled) {
          setError(t("common.loginRequired"));
          setIsLoading(false);
        }
        return;
      }

      setIsLoading(true);
      setError(null);
      try {
        const result = await getSagaLogDays(token, { page, limit: PAGE_SIZE });
        if (!cancelled) {
          setDays(result.data);
          setTotalPages(result.meta.totalPages);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : t("sagaLogs.loadFailed"));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [page, t]);

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t("sagaLogs.title")}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        {isLoading && <LoadingState label={t("sagaLogs.loading")} />}
        {!isLoading && error && <ErrorState message={error} />}

        {!isLoading && !error && (
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--saga-days admin-table__row--head">
              <span>{t("sagaLogs.days.date")}</span>
              <span>{t("sagaLogs.days.entries")}</span>
              <span>{t("sagaLogs.days.warning")}</span>
            </div>
            {days.map((day) => (
              <Link
                key={day.date}
                href={`/admin/saga-logs/${day.date}`}
                className={`admin-table__row admin-table__row--saga-days admin-table__row--body${
                  day.hasWarning ? " admin-table__row--warning" : ""
                }`}
              >
                <span className="admin-table__name">{format.isoDay(day.date)}</span>
                <span>{day.totalCount}</span>
                <span>
                  {day.hasWarning ? (
                    <span className="admin-status-badge admin-status-badge--warning">
                      {t("sagaLogs.days.hasWarning")}
                    </span>
                  ) : (
                    <span className="admin-status-badge admin-status-badge--active">
                      {t("sagaLogs.days.normal")}
                    </span>
                  )}
                </span>
              </Link>
            ))}
            {days.length === 0 && (
              <div className="admin-table__empty">{t("sagaLogs.days.empty")}</div>
            )}
          </div>
        )}
        {!isLoading && !error && (
          <Pagination page={page} totalPages={totalPages} onPageChange={setPage} />
        )}
      </section>
    </>
  );
}
