"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { ApiError, confirmOrderRefund, getAdminOrderDetail, updateOrderStatusAdmin } from "@/lib/api";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";
import { getColorSwatch } from "@/lib/format/color";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import type { Order, OrderStatus } from "@/types/order";

interface AdminOrderDetailPageProps {
  id: string;
}

// Admin order detail: items, shipping info and full status history of ANY order (not just the
// caller's own, unlike OrderDetailPage.tsx), plus:
// - the cancellation reason when the order is CANCELLED, from the `note` of the most recent
//   CANCELLED status-history entry (where order-service writes a payment failure).
// - a status-change control offering only the statuses the admin may move this order to,
//   mirroring order-service's transition rules. A server rejection (e.g. 409 when the order
//   changed meanwhile) is shown inline, not thrown.
// Notes written by the system arrive in the language of the request, so the order loads again
// when `t` (the language) changes.

// Allowed admin targets per current status. PENDING → AWAITING_PAYMENT → CONFIRMED belong to the
// checkout saga, so an admin can only cancel an order that is still in it; COMPLETED and
// CANCELLED are final (no control is shown).
const ADMIN_NEXT_STATUSES: Record<OrderStatus, OrderStatus[]> = {
  PENDING: ["CANCELLED"],
  AWAITING_PAYMENT: ["CANCELLED"],
  CONFIRMED: ["PROCESSING", "CANCELLED"],
  PROCESSING: ["SHIPPING"],
  SHIPPING: ["DELIVERED"],
  DELIVERED: ["COMPLETED"],
  COMPLETED: [],
  CANCELLED: [],
};

const REFUND_REFRESH_DELAY_MS = 1500;

function firstNextStatus(status: OrderStatus): OrderStatus | null {
  return ADMIN_NEXT_STATUSES[status][0] ?? null;
}

export function AdminOrderDetailPage({ id }: AdminOrderDetailPageProps) {
  const t = useTranslations("admin");
  const labels = useLabels();
  const format = useFormatters();
  const [order, setOrder] = useState<Order | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [nextStatus, setNextStatus] = useState<OrderStatus | null>(null);
  const [statusNote, setStatusNote] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [statusError, setStatusError] = useLocalizedState<string | null>(null);
  const [isConfirmingRefund, setIsConfirmingRefund] = useState(false);
  const [refundMessage, setRefundMessage] = useLocalizedState<string | null>(null);

  async function loadOrder() {
    const token = getAccessToken();
    if (!token) {
      setError(t("orderDetail.loginRequired"));
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    setError(null);
    try {
      const result = await getAdminOrderDetail(token, id);
      setOrder(result);
      setNextStatus(firstNextStatus(result.status));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("orderDetail.loadFailed"));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function run() {
      const token = getAccessToken();
      if (!token) {
        if (!cancelled) {
          setError(t("orderDetail.loginRequired"));
          setIsLoading(false);
        }
        return;
      }

      setIsLoading(true);
      setError(null);
      try {
        const result = await getAdminOrderDetail(token, id);
        if (!cancelled) {
          setOrder(result);
          setNextStatus(firstNextStatus(result.status));
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : t("orderDetail.loadFailed"));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [id, t]);

  async function handleStatusSubmit() {
    if (!nextStatus) return;
    const token = getAccessToken();
    if (!token) {
      setStatusError(t("common.loginRequiredForAction"));
      return;
    }

    setIsSubmitting(true);
    setStatusError(null);
    try {
      await updateOrderStatusAdmin(token, id, nextStatus, statusNote.trim() || undefined);
      setStatusNote("");
      await loadOrder();
    } catch (err) {
      setStatusError(
        err instanceof ApiError ? err.message : t("orderDetail.update.failed"),
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleConfirmRefund() {
    const token = getAccessToken();
    if (!token) return;
    if (!window.confirm(t("orderDetail.refund.confirmDialog"))) return;

    setIsConfirmingRefund(true);
    setRefundMessage(null);
    try {
      await confirmOrderRefund(token, id);
      // The order turns REFUNDED through the saga, usually within a second.
      await new Promise((resolve) => window.setTimeout(resolve, REFUND_REFRESH_DELAY_MS));
      await loadOrder();
      setRefundMessage(t("orderDetail.refund.recorded"));
    } catch (err) {
      setRefundMessage(err instanceof ApiError ? err.message : t("orderDetail.refund.failed"));
    } finally {
      setIsConfirmingRefund(false);
    }
  }

  if (isLoading) return <LoadingState label={t("orderDetail.loading")} />;
  if (error) return <ErrorState message={error} />;
  if (!order) return <ErrorState message={t("orderDetail.notFound")} />;

  // The most recent CANCELLED status-history entry — order.status already reflects the latest
  // transition, so "latest entry is CANCELLED" is exactly "order.status === CANCELLED"; among
  // (normally one) CANCELLED entries, pick the one with the newest changedAt for its note.
  const latestCancelEntry =
    order.status === "CANCELLED"
      ? [...order.statusHistories]
          .filter((entry) => entry.status === "CANCELLED")
          .sort((a, b) => new Date(b.changedAt).getTime() - new Date(a.changedAt).getTime())[0]
      : undefined;

  const nextStatusOptions = ADMIN_NEXT_STATUSES[order.status];
  // Money received by bank transfer for a cancelled order has to be sent back by hand.
  const needsManualRefund =
    order.status === "CANCELLED" &&
    order.paymentStatus === "PAID" &&
    order.paymentMethod === "SEPAY";

  return (
    <article aria-labelledby="admin-order-detail-heading" className="order-detail">
      <Link href="/admin/orders" className="product-detail__back-link">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M19 12H5M12 19l-7-7 7-7" />
        </svg>
        {t("orderDetail.backToList")}
      </Link>

      <h1 id="admin-order-detail-heading">{t("orderDetail.heading", { code: order.orderCode })}</h1>
      <p className="order-detail__status">
        {t("orderDetail.status", { status: labels.orderStatus(order.status) })}
      </p>
      <p className="order-detail__status">
        {t("orderDetail.payment", { status: labels.paymentStatus(order.paymentStatus) })}
      </p>

      {latestCancelEntry?.note && (
        <div className="order-detail__failure-note" role="alert">
          {t.rich("orderDetail.cancelReason", {
            reason: latestCancelEntry.note,
            strong: (chunks) => <strong>{chunks}</strong>,
          })}
        </div>
      )}

      {needsManualRefund && (
        <div className="order-detail__payment-failed" role="alert">
          <p className="order-detail__payment-failed-title">{t("orderDetail.refund.title")}</p>
          <p>{t("orderDetail.refund.text")}</p>
          <button
            type="button"
            className="btn btn--primary btn--small"
            onClick={() => void handleConfirmRefund()}
            disabled={isConfirmingRefund}
          >
            {isConfirmingRefund
              ? t("orderDetail.refund.confirming")
              : t("orderDetail.refund.confirm")}
          </button>
        </div>
      )}
      {refundMessage && <p role="status">{refundMessage}</p>}

      <section aria-label={t("orderDetail.shipping.title")} className="order-detail__section">
        <h2>{t("orderDetail.shipping.title")}</h2>
        <p>{t("orderDetail.shipping.receiver", { value: order.receiverName })}</p>
        <p>{t("orderDetail.shipping.phone", { value: order.receiverPhone })}</p>
        <p>{t("orderDetail.shipping.address", { value: order.shippingAddress })}</p>
        {order.note && <p>{t("orderDetail.shipping.note", { value: order.note })}</p>}
        <p>
          {t("orderDetail.shipping.paymentMethod", {
            value: labels.paymentMethod(order.paymentMethod),
          })}
        </p>
      </section>

      <section aria-label={t("orderDetail.items.label")} className="order-detail__section">
        <h2>{t("orderDetail.items.title")}</h2>
        <ul className="order-detail__items">
          {order.items.map((item) => (
            <li key={item.id} className="order-item">
              <span className="order-item__product">
                <span
                  className="swatch swatch--inline"
                  style={{ backgroundColor: item.colorHex ?? getColorSwatch(item.color).hex }}
                  role="img"
                  aria-label={labels.color(item.color)}
                  title={labels.color(item.color)}
                />
                {item.productName} ({labels.color(item.color)}, {item.size}) x{item.quantity}
              </span>
              <span>{format.price(item.subtotal)}</span>
            </li>
          ))}
        </ul>
        <p className="order-detail__total">
          {t.rich("orderDetail.items.total", {
            amount: format.price(order.totalAmount),
            strong: (chunks) => <strong>{chunks}</strong>,
          })}
        </p>
      </section>

      {nextStatusOptions.length > 0 && nextStatus && (
        <section aria-label={t("orderDetail.update.label")} className="order-detail__section">
          <h2>{t("orderDetail.update.title")}</h2>
          <div className="order-detail__actions">
            <label htmlFor="admin-order-status-select">
              {t("orderDetail.update.newStatus")}
              <select
                id="admin-order-status-select"
                value={nextStatus}
                onChange={(event) => setNextStatus(event.target.value as OrderStatus)}
              >
                {nextStatusOptions.map((value) => (
                  <option key={value} value={value}>
                    {labels.orderStatus(value)}
                  </option>
                ))}
              </select>
            </label>

            <label htmlFor="admin-order-status-note">
              {t("orderDetail.update.note")}
              <input
                id="admin-order-status-note"
                type="text"
                value={statusNote}
                onChange={(event) => setStatusNote(event.target.value)}
                placeholder={t("orderDetail.update.notePlaceholder")}
              />
            </label>

            <button
              type="button"
              className="btn btn--primary"
              onClick={handleStatusSubmit}
              disabled={isSubmitting}
            >
              {isSubmitting ? t("orderDetail.update.submitting") : t("orderDetail.update.submit")}
            </button>

            {statusError && (
              <p role="alert" className="error-state">
                {statusError}
              </p>
            )}
          </div>
        </section>
      )}

      <section aria-label={t("orderDetail.history")} className="order-detail__section">
        <h2>{t("orderDetail.history")}</h2>
        <ul className="order-detail__history">
          {order.statusHistories.map((entry) => (
            <li key={entry.id}>
              <span>{labels.orderStatus(entry.status)}</span>
              {entry.note && <span> — {entry.note}</span>}
              <span> ({format.dateTime(entry.changedAt)})</span>
            </li>
          ))}
        </ul>
      </section>
    </article>
  );
}
