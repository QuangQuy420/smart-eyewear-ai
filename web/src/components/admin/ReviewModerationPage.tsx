"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { RatingStars } from "@/components/reviews/RatingStars";
import { usePageParam } from "@/hooks/usePageParam";
import { ApiError, getAdminReviews, setReviewStatus } from "@/lib/api";
import { useFormatters } from "@/i18n/useFormatters";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";
import type { AdminReview, ReviewStatus } from "@/types/engagement";

const PAGE_SIZE = 20;

const REVIEW_STATUSES: ReviewStatus[] = ["PUBLISHED", "HIDDEN"];

// Every review across products, filterable by status, with a hide/show toggle.
export function ReviewModerationPage() {
  const t = useTranslations("admin");
  const format = useFormatters();
  const [status, setStatus] = useState<ReviewStatus | undefined>(undefined);
  const [page, setPage] = usePageParam();
  const [reviews, setReviews] = useState<AdminReview[]>([]);
  const [totalPages, setTotalPages] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [actionError, setActionError] = useLocalizedState<string | null>(null);
  // Bumped to reload the current page after a status change.
  const [reloadKey, setReloadKey] = useState(0);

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
        const result = await getAdminReviews(token, { status, page, limit: PAGE_SIZE });
        if (!cancelled) {
          setReviews(result.data);
          setTotalPages(result.meta.totalPages);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : t("reviews.loadFailed"));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [status, page, reloadKey, t]);

  function handleStatusChange(value: string) {
    setStatus(value ? (value as ReviewStatus) : undefined);
    setPage(1);
  }

  async function handleToggle(review: AdminReview) {
    const token = getAccessToken();
    if (!token) {
      setActionError(t("common.loginRequired"));
      return;
    }

    const nextStatus: ReviewStatus = review.status === "PUBLISHED" ? "HIDDEN" : "PUBLISHED";
    setUpdatingId(review.id);
    setActionError(null);
    try {
      const updated = await setReviewStatus(token, review.id, nextStatus);
      setReviews((current) =>
        current.map((item) => (item.id === review.id ? { ...item, status: updated.status } : item)),
      );
      // Reload from the server so, under a status filter, the changed row drops out and the
      // page refills from the next rows; the last row of a later page goes back one page.
      if (status && reviews.length === 1 && page > 1) setPage(page - 1);
      else setReloadKey((key) => key + 1);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : t("reviews.updateFailed"));
    } finally {
      setUpdatingId(null);
    }
  }

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t("reviews.title")}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <div className="admin-toolbar">
          <label htmlFor="admin-reviews-status-filter" className="orders-page__filter">
            {t("common.filterByStatus")}
            <select
              id="admin-reviews-status-filter"
              value={status ?? ""}
              onChange={(event) => handleStatusChange(event.target.value)}
            >
              <option value="">{t("common.all")}</option>
              {REVIEW_STATUSES.map((value) => (
                <option key={value} value={value}>
                  {t(`reviews.status.${value}`)}
                </option>
              ))}
            </select>
          </label>
        </div>

        {actionError && <ErrorState message={actionError} />}
        {isLoading && <LoadingState label={t("reviews.loading")} />}
        {!isLoading && error && <ErrorState message={error} />}

        {!isLoading && !error && (
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--reviews admin-table__row--head">
              <span>{t("reviews.columns.product")}</span>
              <span>{t("reviews.columns.reviewer")}</span>
              <span>{t("reviews.columns.rating")}</span>
              <span>{t("reviews.columns.comment")}</span>
              <span>{t("reviews.columns.status")}</span>
              <span />
            </div>
            {reviews.map((review) => (
              <div
                key={review.id}
                className="admin-table__row admin-table__row--reviews admin-table__row--body"
              >
                <span className="admin-table__name">{review.productName}</span>
                <span>
                  {review.reviewerName}
                  <span className="admin-table__tag">
                    {" "}
                    · {format.date(review.createdAt)}
                  </span>
                </span>
                <span>
                  <RatingStars rating={review.rating} />
                </span>
                <span className="admin-table__comment">{review.comment ?? "—"}</span>
                <span
                  className={`admin-status-badge${review.status === "PUBLISHED" ? " admin-status-badge--active" : ""}`}
                >
                  {t(`reviews.status.${review.status}`)}
                </span>
                <span className="admin-table__actions">
                  <button
                    type="button"
                    className="btn btn--outline btn--small"
                    onClick={() => void handleToggle(review)}
                    disabled={updatingId === review.id}
                  >
                    {review.status === "PUBLISHED" ? t("reviews.hide") : t("reviews.show")}
                  </button>
                </span>
              </div>
            ))}
            {reviews.length === 0 && (
              <div className="admin-table__empty">{t("reviews.empty")}</div>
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
