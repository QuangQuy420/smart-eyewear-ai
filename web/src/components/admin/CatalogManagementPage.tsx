"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "@/lib/api";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { useLabels } from "@/i18n/useLabels";
import { usePageParam } from "@/hooks/usePageParam";
import type { PageParams, Paginated } from "@/types/api";
import type { Brand, CreateBrandPayload } from "@/types/product";
import type { Category, CreateCategoryPayload } from "@/types/category";

const PAGE_SIZE = 20;

interface ResourceConfig<T extends Brand | Category> {
  // Message group of the page: `admin.brands` or `admin.categories`, which have the same keys.
  kind: "brands" | "categories";
  getItems: (params: PageParams) => Promise<Paginated<T>>;
  create: (payload: CreateBrandPayload | CreateCategoryPayload, token: string) => Promise<T>;
  update: (
    id: string,
    payload: CreateBrandPayload | CreateCategoryPayload,
    token: string,
  ) => Promise<T>;
  remove: (id: string, token: string) => Promise<void>;
}

export function CatalogManagementPage<T extends Brand | Category>({
  config,
}: {
  config: ResourceConfig<T>;
}) {
  const t = useTranslations("admin");
  const labels = useLabels();
  const locale = useLocale();
  const { kind } = config;
  const isBrand = kind === "brands";
  const configRef = useRef(config);
  const [items, setItems] = useState<T[]>([]);
  const [page, setPage] = usePageParam();
  const [totalPages, setTotalPages] = useState(1);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useLocalizedState<string | null>(null);
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState<T | null | undefined>(undefined);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  async function loadItems() {
    setIsLoading(true);
    setLoadError(null);
    try {
      const result = await config.getItems({ page, limit: PAGE_SIZE });
      setItems(result.data);
      setTotalPages(result.meta.totalPages);
    } catch (error) {
      setLoadError(error instanceof ApiError ? error.message : t(`${kind}.loadFailed`));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function loadItemsEffect() {
      setIsLoading(true);
      setLoadError(null);
      try {
        const result = await configRef.current.getItems({ page, limit: PAGE_SIZE });
        if (!cancelled) {
          setItems(result.data);
          setTotalPages(result.meta.totalPages);
        }
      } catch (error) {
        if (!cancelled) {
          setLoadError(
            error instanceof ApiError
              ? error.message
              : t(`${kind}.loadFailed`),
          );
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void loadItemsEffect();

    return () => {
      cancelled = true;
    };
  }, [page, kind, t]);

  // Category names are stored in English and shown translated; brand names are never translated.
  const rows = useMemo(
    () =>
      items.map((item) => ({
        item,
        displayName: isBrand ? item.name : labels.category(item as Category),
      })),
    [items, isBrand, labels],
  );
  const term = search.trim().toLocaleLowerCase(locale);
  const filteredRows = useMemo(
    () =>
      rows.filter(
        ({ displayName }) => !term || displayName.toLocaleLowerCase(locale).includes(term),
      ),
    [rows, term, locale],
  );

  async function handleDelete(item: T, displayName: string) {
    if (!window.confirm(t(`${kind}.confirmDelete`, { name: displayName }))) {
      return;
    }

    const token = getAccessToken();
    if (!token) {
      setActionError(t("common.loginRequiredForAction"));
      return;
    }

    setActionError(null);
    setDeletingId(item.id);
    try {
      await config.remove(item.id, token);
      // Deleting the only row of a later page: go back one page (that change reloads).
      if (items.length === 1 && page > 1) setPage(page - 1);
      else await loadItems();
    } catch (error) {
      setActionError(
        error instanceof ApiError
          ? error.message
          : t(`${kind}.deleteFailed`),
      );
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t(`${kind}.title`)}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <div className="admin-toolbar">
          <div className="search-field">
            <input
              type="search"
              className="search-input"
              aria-label={t(`${kind}.search`)}
              placeholder={t(`${kind}.search`)}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <button type="button" className="btn btn--primary" onClick={() => setEditing(null)}>
            + {t(`${kind}.add`)}
          </button>
        </div>

        {actionError && <ErrorState message={actionError} />}
        {isLoading && <LoadingState label={t(`${kind}.loading`)} />}
        {!isLoading && loadError && <ErrorState message={loadError} />}
        {!isLoading && !loadError && (
          <div className="admin-table">
            <div className={`admin-table__row admin-table__row--catalog admin-table__row--head${isBrand ? " admin-table__row--brands" : ""}`}>
              <span>{t("catalog.name")}</span>
              {isBrand ? <><span>{t("catalog.logo")}</span><span>{t("catalog.description")}</span></> : <span>{t("catalog.slug")}</span>}
              <span></span>
            </div>
            {filteredRows.map(({ item, displayName }) => (
              <div key={item.id} className={`admin-table__row admin-table__row--catalog admin-table__row--body${isBrand ? " admin-table__row--brands" : ""}`}>
                <span className="admin-table__name">{displayName}</span>
                {isBrand ? <><span>{(item as Brand).logoUrl || "—"}</span><span>{(item as Brand).description || "—"}</span></> : <span>{(item as Category).slug}</span>}
                <div className="admin-table__actions">
                  <button type="button" className="admin-icon-btn" aria-label={t("common.editItem", { name: displayName })} onClick={() => setEditing(item)}>
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M12 20h9" />
                      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" />
                    </svg>
                  </button>
                  <button type="button" className="admin-icon-btn admin-icon-btn--danger" aria-label={t("common.deleteItem", { name: displayName })} disabled={deletingId === item.id} onClick={() => handleDelete(item, displayName)}>
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M3 6h18" />
                      <path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m3 0-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                    </svg>
                  </button>
                </div>
              </div>
            ))}
            {filteredRows.length === 0 && <div className="admin-table__empty">{t(`${kind}.empty`)}</div>}
          </div>
        )}
        {!isLoading && !loadError && (
          <Pagination page={page} totalPages={totalPages} onPageChange={setPage} />
        )}
      </section>

      {editing !== undefined && (
        <CatalogFormModal
          item={editing}
          config={config}
          onClose={() => setEditing(undefined)}
          onSaved={async () => {
            setEditing(undefined);
            await loadItems();
          }}
        />
      )}
    </>
  );
}

function CatalogFormModal<T extends Brand | Category>({
  item,
  config,
  onClose,
  onSaved,
}: {
  item: T | null;
  config: ResourceConfig<T>;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const t = useTranslations("admin");
  const { kind } = config;
  const isBrand = kind === "brands";
  const [name, setName] = useState(item?.name ?? "");
  const [logoUrl, setLogoUrl] = useState(isBrand && item ? (item as Brand).logoUrl ?? "" : "");
  const [description, setDescription] = useState(isBrand && item ? (item as Brand).description ?? "" : "");
  const [submitError, setSubmitError] = useLocalizedState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit() {
    const trimmedName = name.trim();
    if (!trimmedName) {
      setSubmitError(t(`${kind}.nameRequired`));
      return;
    }
    if (isBrand && logoUrl.trim()) {
      try {
        new URL(logoUrl.trim());
      } catch {
        setSubmitError(t("catalog.logoUrlInvalid"));
        return;
      }
    }

    const token = getAccessToken();
    if (!token) {
      setSubmitError(t("common.loginRequiredForAction"));
      return;
    }

    const payload: CreateBrandPayload | CreateCategoryPayload = isBrand
      ? { name: trimmedName, logoUrl: logoUrl.trim() || null, description: description.trim() || null }
      : { name: trimmedName };

    setIsSubmitting(true);
    setSubmitError(null);
    try {
      if (item) {
        await config.update(item.id, payload, token);
      } else {
        await config.create(payload, token);
      }
      await onSaved();
    } catch (error) {
      setSubmitError(error instanceof ApiError ? error.message : t(`${kind}.saveFailed`));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="modal-overlay" role="presentation" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="catalog-form-heading" onClick={(event) => event.stopPropagation()}>
        <div className="modal__header">
          <h2 id="catalog-form-heading">{item ? t(`${kind}.edit`) : t(`${kind}.add`)}</h2>
          <button type="button" className="modal__close" onClick={onClose} aria-label={t("common.close")}>×</button>
        </div>
        <div className="admin-form-field">
          <label htmlFor="catalog-name">{t(`${kind}.nameLabel`)}</label>
          <input id="catalog-name" type="text" className="admin-form-input" value={name} onChange={(event) => setName(event.target.value)} />
        </div>
        {isBrand && <>
          <div className="admin-form-field">
            <label htmlFor="catalog-logo">{t("catalog.logoUrl")}</label>
            <input id="catalog-logo" type="url" className="admin-form-input" value={logoUrl} onChange={(event) => setLogoUrl(event.target.value)} placeholder="https://..." />
          </div>
          <div className="admin-form-field">
            <label htmlFor="catalog-description">{t("catalog.description")}</label>
            <textarea id="catalog-description" className="admin-form-textarea" value={description} onChange={(event) => setDescription(event.target.value)} rows={3} />
          </div>
        </>}
        {!isBrand && <p className="admin-form-card__status-hint">{t("catalog.slugHint")}</p>}
        {submitError && <p role="alert" className="error-state">{submitError}</p>}
        <div className="modal__actions">
          <button type="button" className="btn btn--outline" onClick={onClose} disabled={isSubmitting}>{t("common.cancel")}</button>
          <button type="button" className="btn btn--primary" onClick={handleSubmit} disabled={isSubmitting}>{isSubmitting ? t("common.saving") : t("common.save")}</button>
        </div>
      </div>
    </div>
  );
}
