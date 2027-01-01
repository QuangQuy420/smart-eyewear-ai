"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { ErrorState } from "@/components/common/ErrorState";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { LoadingState } from "@/components/common/LoadingState";
import { dispatchCartChange, useCart } from "@/hooks/useCart";
import { ApiError, removeCartItem, updateCartItem } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import { getColorSwatch } from "@/lib/format/color";

// Every change dispatches "cart-change", which keeps the Header badge and this page's own useCart()
// in sync.
//
// The user ticks which items to pay for. The total covers only those, and the checkout link carries
// their variantIds to /checkout in the query string.
//
// An unavailable item (hidden/deleted product, removed variant, not enough stock) stays in the list
// with a reason badge, but it cannot be selected: it is left out of select-all, the selection and
// the total.
export function CartPage() {
  const t = useTranslations("shop.cart");
  const format = useFormatters();
  const labels = useLabels();
  const { cart, isLoading, error, refetch } = useCart();
  // One entry per item being changed, so finishing one item's request never re-enables another
  // item that is still in flight.
  const [mutatingVariantIds, setMutatingVariantIds] = useState<Set<string>>(new Set());
  const [mutationError, setMutationError] = useLocalizedState<string | null>(null);
  const [selectedVariantIds, setSelectedVariantIds] = useState<Set<string>>(new Set());

  function toggleSelected(variantId: string) {
    setSelectedVariantIds((current) => {
      const next = new Set(current);
      if (next.has(variantId)) {
        next.delete(variantId);
      } else {
        next.add(variantId);
      }
      return next;
    });
  }

  function setMutating(variantId: string, isMutating: boolean) {
    setMutatingVariantIds((current) => {
      const next = new Set(current);
      if (isMutating) next.add(variantId);
      else next.delete(variantId);
      return next;
    });
  }

  async function handleUpdateQuantity(variantId: string, quantity: number) {
    const token = getAccessToken();
    if (!token || quantity < 1) return;

    setMutating(variantId, true);
    setMutationError(null);
    try {
      await updateCartItem(token, variantId, { quantity });
      dispatchCartChange();
      await refetch();
    } catch (err) {
      setMutationError(
        err instanceof ApiError ? err.message : t("updateFailed"),
      );
    } finally {
      setMutating(variantId, false);
    }
  }

  async function handleRemove(variantId: string) {
    const token = getAccessToken();
    if (!token) return;

    setMutating(variantId, true);
    setMutationError(null);
    try {
      await removeCartItem(token, variantId);
      dispatchCartChange();
      await refetch();
    } catch (err) {
      setMutationError(
        err instanceof ApiError ? err.message : t("removeFailed"),
      );
    } finally {
      setMutating(variantId, false);
    }
  }

  if (isLoading) return <LoadingState label={t("loading")} />;
  if (error) return <ErrorState message={error} />;

  const items = cart?.items ?? [];
  const availableItems = items.filter((item) => item.available);

  const selectedItems = availableItems.filter((item) => selectedVariantIds.has(item.variantId));
  const selectedTotal = selectedItems.reduce((sum, item) => sum + item.subtotal, 0);
  const selectedCount = selectedItems.length;
  const allSelected = availableItems.length > 0 && selectedCount === availableItems.length;

  function toggleSelectAll() {
    setSelectedVariantIds(
      allSelected ? new Set() : new Set(availableItems.map((item) => item.variantId)),
    );
  }

  return (
    <section aria-labelledby="cart-heading" className="cart-page">
      <h1 id="cart-heading">{t("title")}</h1>

      {items.length === 0 ? (
        <p className="cart-page__empty">{t("empty")}</p>
      ) : (
        <>
          {mutationError && (
            <p role="alert" className="error-state">
              {mutationError}
            </p>
          )}

          <label className="cart-page__select-all">
            <input
              type="checkbox"
              checked={allSelected}
              onChange={toggleSelectAll}
              disabled={availableItems.length === 0}
              aria-label={t("selectAllLabel")}
            />
            {t("selectAll")}
          </label>

          <ul className="cart-page__items">
            {items.map((item) => (
              <li
                key={item.variantId}
                className={`cart-item${item.available ? "" : " cart-item--unavailable"}`}
              >
                <input
                  type="checkbox"
                  className="cart-item__checkbox"
                  checked={item.available && selectedVariantIds.has(item.variantId)}
                  onChange={() => toggleSelected(item.variantId)}
                  disabled={!item.available}
                  aria-label={t("selectItem", { name: item.productName })}
                />

                {item.productImageUrl ? (
                  <ImageWithFallback
                    src={item.productImageUrl}
                    alt={item.productName}
                    className="cart-item__image"
                    placeholderClassName="cart-item__image cart-item__image--placeholder"
                  />
                ) : (
                  <div className="cart-item__image cart-item__image--placeholder" />
                )}

                <div className="cart-item__info">
                  <p className="cart-item__name">{item.productName}</p>
                  <p className="cart-item__variant">
                    <span
                      className="swatch swatch--inline"
                      style={{ backgroundColor: item.colorHex ?? getColorSwatch(item.color).hex }}
                      role="img"
                      aria-label={labels.color(item.color)}
                      title={labels.color(item.color)}
                    />
                    {t("variant", { color: labels.color(item.color), size: item.size })}
                  </p>
                  <p className="cart-item__price">{format.price(item.unitPrice)}</p>
                  {!item.available && (
                    <span className="cart-item__unavailable">
                      {labels.cartUnavailable(item.unavailableReason, item.availableStock)}
                    </span>
                  )}
                </div>

                <div className="quantity-stepper">
                  <button
                    type="button"
                    onClick={() => handleUpdateQuantity(item.variantId, item.quantity - 1)}
                    disabled={mutatingVariantIds.has(item.variantId) || item.quantity <= 1}
                    aria-label={t("decreaseItem", { name: item.productName })}
                  >
                    −
                  </button>
                  <span aria-live="polite">{item.quantity}</span>
                  <button
                    type="button"
                    onClick={() => handleUpdateQuantity(item.variantId, item.quantity + 1)}
                    disabled={mutatingVariantIds.has(item.variantId) || item.quantity >= 99}
                    aria-label={t("increaseItem", { name: item.productName })}
                  >
                    +
                  </button>
                </div>

                <p className="cart-item__subtotal">{format.price(item.subtotal)}</p>

                <button
                  type="button"
                  className="btn btn--outline btn--small"
                  onClick={() => handleRemove(item.variantId)}
                  disabled={mutatingVariantIds.has(item.variantId)}
                >
                  {t("remove")}
                </button>
              </li>
            ))}
          </ul>

          <div className="cart-page__summary">
            {selectedCount > 0 ? (
              <p className="cart-page__total">
                {t.rich("total", {
                  count: selectedCount,
                  total: format.price(selectedTotal),
                  strong: (chunks) => <strong>{chunks}</strong>,
                })}
              </p>
            ) : (
              <p className="cart-page__total cart-page__total--empty">
                {t("selectToSeeTotal")}
              </p>
            )}
            {selectedCount > 0 ? (
              <Link
                href={`/checkout?variantIds=${selectedItems
                  .map((item) => encodeURIComponent(item.variantId))
                  .join(",")}`}
                className="btn btn--primary"
              >
                {t("checkout")}
              </Link>
            ) : (
              <button type="button" className="btn btn--primary" disabled>
                {t("checkout")}
              </button>
            )}
          </div>
        </>
      )}
    </section>
  );
}
