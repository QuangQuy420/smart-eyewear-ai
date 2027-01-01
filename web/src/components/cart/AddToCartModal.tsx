"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { useLabels } from "@/i18n/useLabels";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { ApiError, addCartItem } from "@/lib/api";
import { dispatchCartChange } from "@/hooks/useCart";
import { useProduct } from "@/hooks/useProduct";
import { getAccessToken } from "@/lib/auth/session";
import { getColorSwatch } from "@/lib/format/color";
import type { Product } from "@/types/product";

// Same limit as order-service.
const MAX_ITEM_QUANTITY = 99;
const MIN_ITEM_QUANTITY = 1;

interface AddToCartModalProps {
  product: Product;
  onClose: () => void;
}

function sizesFor(product: Product, color: string): string[] {
  return [
    ...new Set(
      product.variants.filter((variant) => variant.color === color).map((variant) => variant.size),
    ),
  ];
}

// Color/size/quantity picker shared by the product cards, the product page and the try-on page. The
// cart needs a variantId, and this is the only place that turns color + size back into a variant.
export function AddToCartModal({ product, onClose }: AddToCartModalProps) {
  const t = useTranslations("shop.addToCart");
  const common = useTranslations("common.actions");
  const productText = useTranslations("shop.product");
  const labels = useLabels();
  const colors = [...new Set(product.variants.map((variant) => variant.color))];

  // A product with only one color (or, once a color is picked, only one size) has nothing to
  // actually choose — auto-pick it so the user isn't blocked on clicking a swatch/button that
  // looks like a static indicator rather than a control. It's still rendered (and shown as
  // selected, via `.swatch--selected`/`.btn--selected`) so the choice stays visible, not hidden.
  const [selectedColor, setSelectedColor] = useState<string | null>(() =>
    colors.length === 1 ? colors[0] : null,
  );
  const [selectedSize, setSelectedSize] = useState<string | null>(() => {
    if (colors.length !== 1) return null;
    const sizes = sizesFor(product, colors[0]);
    return sizes.length === 1 ? sizes[0] : null;
  });
  const [quantity, setQuantity] = useState(MIN_ITEM_QUANTITY);
  const [validationError, setValidationError] = useLocalizedState<string | null>(null);
  const [submitError, setSubmitError] = useLocalizedState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const sizesForColor = selectedColor ? sizesFor(product, selectedColor) : [];

  const selectedVariant =
    selectedColor && selectedSize
      ? product.variants.find(
          (candidate) => candidate.color === selectedColor && candidate.size === selectedSize,
        )
      : null;

  // Stock changes with every checkout elsewhere, so the `product` prop (which may have been
  // fetched well before this modal opened, e.g. from the catalog list) can't be trusted for it —
  // re-fetch GET /products/:id fresh on open to get a live `variant.stock` (product-service
  // computes `quantity - reservedQuantity` from ps_inventory on every call, see
  // ProductVariantResponseDto).
  const {
    product: liveProduct,
    isLoading: isCheckingStock,
    error: stockCheckError,
  } = useProduct(product.id);
  const liveVariant = selectedVariant
    ? liveProduct?.variants.find((candidate) => candidate.id === selectedVariant.id)
    : undefined;
  const stock = liveVariant?.stock ?? null;
  const isOutOfStock = stock !== null && stock <= 0;
  const maxQuantity = stock !== null ? Math.min(MAX_ITEM_QUANTITY, Math.max(stock, 0)) : MAX_ITEM_QUANTITY;

  // Derived, not stored — clamps down if the selected variant's stock is lower than what's
  // already dialed in (e.g. switching from a size with plenty of stock to one with only a couple
  // left), while remembering the user's original intent if they switch back to a roomier variant.
  const clampedQuantity = Math.max(MIN_ITEM_QUANTITY, Math.min(quantity, maxQuantity));

  function handleSelectColor(color: string) {
    setSelectedColor(color);
    const sizes = sizesFor(product, color);
    setSelectedSize(sizes.length === 1 ? sizes[0] : null);
    setValidationError(null);
  }

  function handleSelectSize(size: string) {
    setSelectedSize(size);
    setValidationError(null);
  }

  function handleStepQuantity(delta: number) {
    setQuantity((current) =>
      Math.min(maxQuantity, Math.max(MIN_ITEM_QUANTITY, current + delta)),
    );
  }

  async function handleConfirm() {
    if (!selectedColor || !selectedSize) {
      setValidationError(t("chooseFirst"));
      return;
    }

    if (!selectedVariant) {
      setValidationError(t("variantNotFound"));
      return;
    }

    if (isCheckingStock) {
      setValidationError(t("waitForStock"));
      return;
    }

    if (isOutOfStock) {
      setValidationError(t("outOfStock"));
      return;
    }

    const token = getAccessToken();
    if (!token) {
      setSubmitError(t("logInRequired"));
      return;
    }

    setIsSubmitting(true);
    setSubmitError(null);
    try {
      await addCartItem(token, {
        productId: product.id,
        variantId: selectedVariant.id,
        quantity: clampedQuantity,
      });
      dispatchCartChange();
      onClose();
    } catch (err) {
      setSubmitError(err instanceof ApiError ? err.message : t("failed"));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="modal-overlay" role="presentation" onClick={onClose}>
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-to-cart-heading"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="modal__header">
          <h2 id="add-to-cart-heading">{t("title")}</h2>
          <button
            type="button"
            className="modal__close"
            onClick={onClose}
            aria-label={common("close")}
          >
            ×
          </button>
        </div>

        <p className="modal__product-name">{product.name}</p>

        <section aria-label={t("chooseColor")} className="modal__section">
          <p className="modal__section-label">{productText("frameColor")}</p>
          {colors.length === 0 ? (
            <p>{productText("noColors")}</p>
          ) : (
            <ul className="product-detail__swatches">
              {colors.map((color) => {
                // Prefer the variant's own colorHex; fall back to the swatch known for the name.
                const variantOfColor = product.variants.find((variant) => variant.color === color);
                const hex = variantOfColor?.colorHex ?? getColorSwatch(color).hex;
                const colorName = labels.color(color);
                const isSelected = color === selectedColor;
                return (
                  <li key={color} className="swatch-item">
                    <button
                      type="button"
                      className={`swatch swatch--selectable${isSelected ? " swatch--selected" : ""}`}
                      style={{ backgroundColor: hex }}
                      aria-pressed={isSelected}
                      aria-label={colorName}
                      title={colorName}
                      onClick={() => handleSelectColor(color)}
                    />
                    <span className="swatch-label">{colorName}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        {selectedColor && (
          <section aria-label={t("chooseSize")} className="modal__section">
            <p className="modal__section-label">{t("size")}</p>
            <ul className="modal__size-list">
              {sizesForColor.map((size) => (
                <li key={size}>
                  <button
                    type="button"
                    className={`btn btn--outline btn--small${size === selectedSize ? " btn--selected" : ""}`}
                    aria-pressed={size === selectedSize}
                    onClick={() => handleSelectSize(size)}
                  >
                    {size}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section aria-label={t("quantity")} className="modal__section">
          <p className="modal__section-label">{t("quantity")}</p>
          <div className="quantity-stepper">
            <button
              type="button"
              onClick={() => handleStepQuantity(-1)}
              disabled={clampedQuantity <= MIN_ITEM_QUANTITY}
              aria-label={t("decrease")}
            >
              −
            </button>
            <span aria-live="polite">{clampedQuantity}</span>
            <button
              type="button"
              onClick={() => handleStepQuantity(1)}
              disabled={clampedQuantity >= maxQuantity}
              aria-label={t("increase")}
            >
              +
            </button>
          </div>

          {selectedVariant && isCheckingStock && (
            <p className="modal__stock-note">{t("checkingStock")}</p>
          )}
          {selectedVariant && !isCheckingStock && stockCheckError && (
            <p role="alert" className="error-state">
              {stockCheckError}
            </p>
          )}
          {selectedVariant && !isCheckingStock && !stockCheckError && stock !== null && (
            <p
              role={isOutOfStock ? "alert" : undefined}
              className={isOutOfStock ? "error-state" : "modal__stock-note"}
            >
              {t("stock", { count: Math.max(stock, 0) })}
            </p>
          )}
        </section>

        {validationError && (
          <p role="alert" className="error-state">
            {validationError}
          </p>
        )}
        {submitError && (
          <p role="alert" className="error-state">
            {submitError}
          </p>
        )}

        <div className="modal__actions">
          <button
            type="button"
            className="btn btn--outline"
            onClick={onClose}
            disabled={isSubmitting}
          >
            {common("cancel")}
          </button>
          <button
            type="button"
            className="btn btn--primary"
            onClick={handleConfirm}
            disabled={isSubmitting || Boolean(selectedVariant && (isCheckingStock || isOutOfStock))}
          >
            {isSubmitting ? t("adding") : t("title")}
          </button>
        </div>
      </div>
    </div>
  );
}
