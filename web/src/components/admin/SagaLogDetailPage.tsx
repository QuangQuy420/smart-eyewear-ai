"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, getOrderSagaLogs } from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { usePageParam } from "@/hooks/usePageParam";
import { getAccessToken } from "@/lib/auth/session";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import type { OrderSagaLog } from "@/types/saga-log";

const PAGE_SIZE = 20;

interface SagaLogDetailPageProps {
  orderId: string;
  date: string;
}

// Order processing log, full saga timeline of one order. Each row is one saga event: the service
// that sent it, the service it was addressed to (for RECONCILIATION_RESENT, where the retry went),
// success or failure (from `level`), the error reason (`errorDetail`, only on WARN rows) and the
// number of automatic retries so far (`retryCount`, only on RECONCILIATION_* rows).
//
// The API returns no order code, so the heading shows the order id. `errorDetail` arrives in the
// language of the request, so the page loads again when `t` (the language) changes.
export function SagaLogDetailPage({ orderId, date }: SagaLogDetailPageProps) {
  const t = useTranslations("admin");
  const labels = useLabels();
  const format = useFormatters();
  const [logs, setLogs] = useState<OrderSagaLog[]>([]);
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
        const result = await getOrderSagaLogs(token, orderId, { page, limit: PAGE_SIZE });
        if (!cancelled) {
          setLogs(result.data);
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
  }, [orderId, page, t]);

  const sortedLogs = [...logs].sort(
    (a, b) => new Date(a.occurredAt).getTime() - new Date(b.occurredAt).getTime(),
  );

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t("sagaLogs.detail.title")}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <Link href={`/admin/saga-logs/${date}`} className="product-detail__back-link">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M19 12H5M12 19l-7-7 7-7" />
          </svg>
          {t("sagaLogs.detail.backToDay")}
        </Link>

        {isLoading && <LoadingState label={t("sagaLogs.loading")} />}
        {!isLoading && error && <ErrorState message={error} />}

        {!isLoading && !error && (
          <article className="order-detail__section">
            <h2>{t("sagaLogs.detail.timeline", { id: orderId })}</h2>
            <div className="admin-table">
              <div className="admin-table__row admin-table__row--saga-detail admin-table__row--head">
                <span>{t("sagaLogs.detail.time")}</span>
                <span>{t("sagaLogs.detail.stage")}</span>
                <span>{t("sagaLogs.detail.source")}</span>
                <span>{t("sagaLogs.detail.target")}</span>
                <span>{t("sagaLogs.detail.status")}</span>
                <span>{t("sagaLogs.detail.note")}</span>
                <span>{t("sagaLogs.detail.retries")}</span>
              </div>
              {sortedLogs.map((entry, index) => (
                <div
                  key={`${entry.stage}-${entry.occurredAt}-${index}`}
                  className={`admin-table__row admin-table__row--saga-detail admin-table__row--body${
                    entry.level === "WARN" ? " admin-table__row--warning" : ""
                  }`}
                >
                  <span>{format.dateTime(entry.occurredAt)}</span>
                  <span className="admin-table__name">{labels.sagaStage(entry.stage)}</span>
                  <span>{labels.sagaService(entry.sourceService)}</span>
                  <span>{labels.sagaService(entry.targetService)}</span>
                  <span>
                    <span
                      className={`admin-status-badge${
                        entry.level === "WARN" ? " admin-status-badge--warning" : " admin-status-badge--active"
                      }`}
                    >
                      {labels.sagaRowStatus(entry.level)}
                    </span>
                  </span>
                  <span>{entry.errorDetail ?? "—"}</span>
                  <span>{entry.retryCount ?? "—"}</span>
                </div>
              ))}
            </div>
            {sortedLogs.length === 0 && (
              <div className="admin-table__empty">{t("sagaLogs.detail.empty")}</div>
            )}
          </article>
        )}
        {!isLoading && !error && (
          <Pagination page={page} totalPages={totalPages} onPageChange={setPage} />
        )}
      </section>
    </>
  );
}
