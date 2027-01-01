"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, getSagaLogsForDay } from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { usePageParam } from "@/hooks/usePageParam";
import { getAccessToken } from "@/lib/auth/session";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import type { OrderLogSummary } from "@/types/saga-log";

const PAGE_SIZE = 20;

interface SagaLogOrdersPageProps {
  date: string;
}

// Order processing log, order list for one day: one row per order with
// saga-log activity on `date`, showing how many entries it has and the worst (most severe)
// level among them, so an operator can tell at a glance which orders need a closer look.
export function SagaLogOrdersPage({ date }: SagaLogOrdersPageProps) {
  const t = useTranslations("admin");
  const labels = useLabels();
  const format = useFormatters();
  const [orders, setOrders] = useState<OrderLogSummary[]>([]);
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
        const result = await getSagaLogsForDay(token, date, { page, limit: PAGE_SIZE });
        if (!cancelled) {
          setOrders(result.data);
          setTotalPages(result.meta.totalPages);
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof ApiError ? err.message : t("sagaLogs.day.loadFailed"),
          );
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [date, page, t]);

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">
          {t("sagaLogs.day.title", { date: format.isoDay(date) })}
        </div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <Link href="/admin/saga-logs" className="product-detail__back-link">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M19 12H5M12 19l-7-7 7-7" />
          </svg>
          {t("sagaLogs.day.backToDays")}
        </Link>

        {isLoading && <LoadingState label={t("sagaLogs.day.loading")} />}
        {!isLoading && error && <ErrorState message={error} />}

        {!isLoading && !error && (
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--saga-orders admin-table__row--head">
              <span>{t("sagaLogs.day.orderCode")}</span>
              <span>{t("sagaLogs.day.entries")}</span>
              <span>{t("sagaLogs.day.worstLevel")}</span>
              <span>{t("sagaLogs.day.lastActivity")}</span>
            </div>
            {orders.map((order) => (
              <Link
                key={order.orderId}
                href={`/admin/saga-logs/${date}/${order.orderId}`}
                className={`admin-table__row admin-table__row--saga-orders admin-table__row--body${
                  order.worstLevel === "WARN" ? " admin-table__row--warning" : ""
                }`}
              >
                <span className="admin-table__name">{order.orderCode}</span>
                <span>{order.entryCount}</span>
                <span>
                  <span
                    className={`admin-status-badge${
                      order.worstLevel === "WARN" ? " admin-status-badge--warning" : " admin-status-badge--active"
                    }`}
                  >
                    {labels.sagaLevel(order.worstLevel)}
                  </span>
                </span>
                <span>{format.dateTime(order.lastOccurredAt)}</span>
              </Link>
            ))}
            {orders.length === 0 && (
              <div className="admin-table__empty">
                {t("sagaLogs.day.empty")}
              </div>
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
