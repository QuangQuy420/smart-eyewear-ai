"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { useOrders } from "@/hooks/useOrders";
import { usePageParam } from "@/hooks/usePageParam";
import { ORDER_STATUSES } from "@/lib/labels";
import type { OrderStatus } from "@/types/order";

const PAGE_SIZE = 10;

// Paginated order history for the logged-in user, with an optional status filter.
export function OrderListPage() {
  const t = useTranslations("shop.orders");
  const format = useFormatters();
  const labels = useLabels();
  const [status, setStatus] = useState<OrderStatus | undefined>(undefined);
  const [page, setPage] = usePageParam();

  const { orders, meta, isLoading, error } = useOrders({ status, page, limit: PAGE_SIZE });

  function handleStatusChange(value: string) {
    setStatus(value ? (value as OrderStatus) : undefined);
    setPage(1);
  }

  return (
    <section aria-labelledby="orders-heading" className="orders-page">
      <h1 id="orders-heading">{t("title")}</h1>

      <label htmlFor="orders-status-filter" className="orders-page__filter">
        {t("filterByStatus")}
        <select
          id="orders-status-filter"
          value={status ?? ""}
          onChange={(event) => handleStatusChange(event.target.value)}
        >
          <option value="">{t("allStatuses")}</option>
          {ORDER_STATUSES.map((value) => (
            <option key={value} value={value}>
              {labels.orderStatus(value)}
            </option>
          ))}
        </select>
      </label>

      {isLoading && <LoadingState label={t("loading")} />}
      {!isLoading && error && <ErrorState message={error} />}

      {!isLoading && !error && orders.length === 0 && (
        <p className="orders-page__empty">{t("empty")}</p>
      )}

      {!isLoading && !error && orders.length > 0 && (
        <>
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--orders admin-table__row--head">
              <span>{t("code")}</span>
              <span>{t("receiver")}</span>
              <span>{t("total")}</span>
              <span>{t("status")}</span>
              <span>{t("date")}</span>
            </div>
            {orders.map((order) => (
              <Link
                key={order.id}
                href={`/orders/${order.id}`}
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
          </div>

          {meta && <Pagination page={page} totalPages={meta.totalPages} onPageChange={setPage} />}
        </>
      )}
    </section>
  );
}
