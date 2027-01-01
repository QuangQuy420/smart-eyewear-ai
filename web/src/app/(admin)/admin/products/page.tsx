"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ApiError, deleteProduct } from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { usePageParam } from "@/hooks/usePageParam";
import { useProducts } from "@/hooks/useProducts";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";

const SEARCH_DEBOUNCE_MS = 300;

export default function AdminProductsPage() {
  const t = useTranslations("admin");
  const labels = useLabels();
  const format = useFormatters();
  const [searchInput, setSearchInput] = useState("");
  // The search term actually sent to the API, trailing the input by SEARCH_DEBOUNCE_MS.
  const [search, setSearch] = useState("");
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useLocalizedState<string | null>(null);

  const [page, setPage] = usePageParam();
  // Search runs on the whole catalog server-side; token + includeAllStatuses so DRAFT /
  // ARCHIVED products are listed and counted for a `product:manage` holder.
  const { products, meta, isLoading, error, refetch } = useProducts(
    { includeAllStatuses: true, page, search: search || undefined },
    getAccessToken(),
  );

  useEffect(() => {
    const handle = window.setTimeout(() => setSearch(searchInput.trim()), SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(handle);
  }, [searchInput]);

  function handleSearchChange(value: string) {
    setSearchInput(value);
    // A new search starts from the first page.
    if (page > 1) setPage(1);
  }

  // The total is the whole catalog (meta.total); the on-sale split only covers the page
  // currently loaded, since the list is paginated.
  const stats = useMemo(() => {
    const onSale = products.filter((p) => p.status === "PUBLISHED").length;
    const outOfStock = products.length - onSale;
    return [
      { label: t("products.stats.total"), value: meta?.total ?? products.length },
      { label: t("products.stats.onSale"), value: onSale },
      { label: t("products.stats.outOfStock"), value: outOfStock },
    ];
  }, [products, meta, t]);

  async function handleDelete(id: string, name: string) {
    if (!window.confirm(t("products.confirmDelete", { name }))) return;

    const token = getAccessToken();
    if (!token) {
      setDeleteError(t("common.loginRequired"));
      return;
    }

    setDeleteError(null);
    setDeletingId(id);
    try {
      await deleteProduct(id, token);
      // Deleting the only row of a later page: go back one page (that change refetches).
      if (products.length === 1 && page > 1) setPage(page - 1);
      else await refetch();
    } catch (err) {
      setDeleteError(err instanceof ApiError ? err.message : t("products.deleteFailed"));
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t("products.title")}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <div className="admin-stats">
          {stats.map((stat) => (
            <div key={stat.label} className="admin-stat-card">
              <div className="admin-stat-card__label">{stat.label}</div>
              <div className="admin-stat-card__value">{format.number(stat.value)}</div>
            </div>
          ))}
        </div>

        <div className="admin-toolbar">
          <div className="search-field">
            <svg
              className="search-field__icon"
              width="15"
              height="15"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              aria-hidden="true"
            >
              <circle cx="11" cy="11" r="7" />
              <path d="M21 21l-4.3-4.3" />
            </svg>
            <input
              type="search"
              className="search-input"
              aria-label={t("products.search")}
              placeholder={t("products.searchPlaceholder")}
              value={searchInput}
              onChange={(event) => handleSearchChange(event.target.value)}
            />
          </div>
          <Link href="/admin/products/new" className="btn btn--primary">
            + {t("products.add")}
          </Link>
        </div>

        {deleteError && <ErrorState message={deleteError} />}

        {isLoading && <LoadingState label={t("products.loading")} />}
        {!isLoading && error && <ErrorState message={error} />}
        {!isLoading && !error && (
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--products admin-table__row--head">
              <span></span>
              <span>{t("products.columns.product")}</span>
              <span>{t("products.columns.sku")}</span>
              <span>{t("products.columns.shape")}</span>
              <span>{t("products.columns.price")}</span>
              <span>{t("products.columns.status")}</span>
              <span></span>
            </div>
            {products.map((product) => {
              const thumbnail = product.images.find((image) => image.isThumbnail) ?? product.images[0];
              const isOnSale = product.status === "PUBLISHED";
              return (
                <div key={product.id} className="admin-table__row admin-table__row--products admin-table__row--body">
                  {thumbnail ? (
                    <ImageWithFallback
                      src={thumbnail.imageUrl}
                      alt={product.name}
                      className="admin-table__thumb"
                      placeholderClassName="admin-table__thumb"
                    />
                  ) : (
                    <div className="admin-table__thumb" role="img" aria-label={product.name} />
                  )}
                  <div>
                    <div className="admin-table__name">{product.name}</div>
                    <div className="admin-table__tag">{product.brand.name}</div>
                  </div>
                  <span className="admin-table__sku">{product.sku}</span>
                  <span className="admin-table__shape">{labels.frameShape(product.frameShape)}</span>
                  <span className="admin-table__price">{format.price(product.basePrice)}</span>
                  <span className={`admin-status-badge${isOnSale ? " admin-status-badge--active" : ""}`}>
                    {t(`products.status.${product.status}`)}
                  </span>
                  <div className="admin-table__actions">
                    <Link
                      href={`/admin/products/${product.id}/edit`}
                      className="admin-icon-btn"
                      aria-label={t("common.editItem", { name: product.name })}
                    >
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <path d="M12 20h9" />
                        <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" />
                      </svg>
                    </Link>
                    <button
                      type="button"
                      className="admin-icon-btn admin-icon-btn--danger"
                      aria-label={t("common.deleteItem", { name: product.name })}
                      disabled={deletingId === product.id}
                      onClick={() => handleDelete(product.id, product.name)}
                    >
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <path d="M3 6h18" />
                        <path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m3 0-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                      </svg>
                    </button>
                  </div>
                </div>
              );
            })}
            {products.length === 0 && (
              <div className="admin-table__empty">
                {search ? t("products.noMatch", { search }) : t("products.empty")}
              </div>
            )}
          </div>
        )}
        {!isLoading && !error && meta && (
          <Pagination page={page} totalPages={meta.totalPages} onPageChange={setPage} />
        )}
      </section>
    </>
  );
}
