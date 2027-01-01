"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, listAdminOrders } from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { usePageParam } from "@/hooks/usePageParam";
import { getAccessToken } from "@/lib/auth/session";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import { ORDER_STATUSES } from "@/lib/labels";
import type { OrderStatus, OrderSummary } from "@/types/order";

const PAGE_SIZE = 20;

// Orders of every customer, with a status filter and pagination (1-based `?page=` in the URL).
// OrderListPage.tsx is the customer-facing equivalent.
export default function AdminOrdersPage() {
  const t = useTranslations("admin");
  const labels = useLabels();
  const format = useFormatters();
  const [status, setStatus] = useState<OrderStatus | undefined>(undefined);
  const [page, setPage] = usePageParam();
  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [totalPages, setTotalPages] = useState(0);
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
        const result = await listAdminOrders(token, { status, page, limit: PAGE_SIZE });
        if (!cancelled) {
          setOrders(result.data);
          setTotalPages(result.meta.totalPages);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : t("orders.loadFailed"));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [status, page, t]);

  function handleStatusChange(value: string) {
    setStatus(value ? (value as OrderStatus) : undefined);
    setPage(1);
  }

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t("orders.title")}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <div className="admin-toolbar">
          <label htmlFor="admin-orders-status-filter" className="orders-page__filter">
            {t("common.filterByStatus")}
            <select
              id="admin-orders-status-filter"
              value={status ?? ""}
              onChange={(event) => handleStatusChange(event.target.value)}
            >
              <option value="">{t("common.all")}</option>
              {ORDER_STATUSES.map((value) => (
                <option key={value} value={value}>
                  {labels.orderStatus(value)}
                </option>
              ))}
            </select>
          </label>
        </div>

        {isLoading && <LoadingState label={t("orders.loading")} />}
        {!isLoading && error && <ErrorState message={error} />}

        {!isLoading && !error && (
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--orders admin-table__row--head">
              <span>{t("orders.columns.code")}</span>
              <span>{t("orders.columns.customer")}</span>
              <span>{t("orders.columns.total")}</span>
              <span>{t("orders.columns.status")}</span>
              <span>{t("orders.columns.createdAt")}</span>
            </div>
            {orders.map((order) => (
              <Link
                key={order.id}
                href={`/admin/orders/${order.id}`}
                className="admin-table__row admin-table__row--orders admin-table__row--body"
              >
                <span className="admin-table__name">{order.orderCode}</span>
                <span>
                  {order.receiverName}
                  <span className="admin-table__tag"> · {order.receiverPhone}</span>
                </span>
                <span className="admin-table__price">{format.price(order.totalAmount)}</span>
                <span className="admin-status-badge">{labels.orderStatus(order.status)}</span>
                <span>{format.dateTime(order.createdAt)}</span>
              </Link>
            ))}
            {orders.length === 0 && (
              <div className="admin-table__empty">{t("orders.empty")}</div>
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
