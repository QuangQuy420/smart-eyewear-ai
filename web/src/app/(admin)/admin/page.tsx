"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { ApiError, getAdminOrdersSummary, getProducts, listUsers } from "@/lib/api";
import { useAdminProfile } from "@/components/admin/AdminGuard";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { hasPermission } from "@/lib/auth/admin-access";
import { getAccessToken } from "@/lib/auth/session";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import { ORDER_STATUSES } from "@/lib/labels";
import type { AdminOrdersSummary } from "@/types/order";

// Admin dashboard: total products/customers/orders plus the number of orders per status. Each
// card loads only when the user holds the permission its API needs.
export default function AdminDashboardPage() {
  const t = useTranslations("admin");
  const labels = useLabels();
  const format = useFormatters();
  const permissions = useAdminProfile()?.permissions ?? [];
  const canSeeProducts = hasPermission(permissions, "product:manage");
  const canSeeCustomers = hasPermission(permissions, "user:manage-roles");
  const canSeeOrders = hasPermission(permissions, "order:manage");

  const [totalProducts, setTotalProducts] = useState(0);
  const [totalCustomers, setTotalCustomers] = useState(0);
  const [ordersSummary, setOrdersSummary] = useState<AdminOrdersSummary | null>(null);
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
        const [productsResult, usersResult, summaryResult] = await Promise.all([
          // Token + includeAllStatuses: the total counts products of every status.
          canSeeProducts ? getProducts({ limit: 1, includeAllStatuses: true }, token) : null,
          canSeeCustomers ? listUsers(token, 1, 1) : null,
          canSeeOrders ? getAdminOrdersSummary(token) : null,
        ]);
        if (!cancelled) {
          setTotalProducts(productsResult?.meta.total ?? 0);
          setTotalCustomers(usersResult?.meta.total ?? 0);
          setOrdersSummary(summaryResult);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : t("dashboard.loadFailed"));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [canSeeProducts, canSeeCustomers, canSeeOrders, t]);

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t("dashboard.title")}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        {isLoading && <LoadingState label={t("dashboard.loading")} />}
        {!isLoading && error && <ErrorState message={error} />}

        {!isLoading && !error && (
          <>
            {(canSeeProducts || canSeeCustomers || canSeeOrders) && (
              <div className="admin-stats">
                {canSeeProducts && (
                  <div className="admin-stat-card">
                    <div className="admin-stat-card__label">{t("dashboard.totalProducts")}</div>
                    <div className="admin-stat-card__value">{format.number(totalProducts)}</div>
                  </div>
                )}
                {canSeeCustomers && (
                  <div className="admin-stat-card">
                    <div className="admin-stat-card__label">{t("dashboard.totalCustomers")}</div>
                    <div className="admin-stat-card__value">{format.number(totalCustomers)}</div>
                  </div>
                )}
                {canSeeOrders && (
                  <div className="admin-stat-card">
                    <div className="admin-stat-card__label">{t("dashboard.totalOrders")}</div>
                    <div className="admin-stat-card__value">{format.number(ordersSummary?.totalOrders ?? 0)}</div>
                  </div>
                )}
              </div>
            )}

            {canSeeOrders && (
              <>
                <h2>{t("dashboard.ordersByStatus")}</h2>
                <div className="admin-stats">
                  {ORDER_STATUSES.map((status) => (
                    <div key={status} className="admin-stat-card">
                      <div className="admin-stat-card__label">{labels.orderStatus(status)}</div>
                      <div className="admin-stat-card__value">
                        {format.number(ordersSummary?.ordersByStatus[status] ?? 0)}
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </>
        )}
      </section>
    </>
  );
}
