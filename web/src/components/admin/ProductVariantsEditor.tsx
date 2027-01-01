"use client";

import { useTranslations } from "next-intl";
import { useState, type SetStateAction } from "react";
import { ApiError, createVariant, deleteVariant, updateVariant } from "@/lib/api";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";
import type { ProductImage, ProductVariant } from "@/types/product";
import type { AdminTranslator } from "./admin-labels";
import { ProductImageManager } from "./ProductImageManager";

interface ProductVariantsEditorProps {
  productId: string | null;
  variants: ProductVariant[];
  images: ProductImage[];
  // Accepts an updater function (ProductEditForm passes its `setVariants`) so consecutive row
  // updates / deletes always apply to the latest list, not a stale render's copy.
  onChange: (next: SetStateAction<ProductVariant[]>) => void;
}

const HEX_COLOR_PATTERN = /^#[0-9A-Fa-f]{6}$/;
const DEFAULT_COLOR_HEX = "#000000";

interface VariantDraft {
  color: string;
  colorHex: string;
  size: string;
  extraPrice: string;
  stock: string;
}

function blankDraft(): VariantDraft {
  return { color: "", colorHex: DEFAULT_COLOR_HEX, size: "", extraPrice: "0", stock: "0" };
}

function draftFromVariant(variant: ProductVariant): VariantDraft {
  return {
    color: variant.color,
    colorHex: variant.colorHex ?? DEFAULT_COLOR_HEX,
    size: variant.size,
    extraPrice: String(variant.extraPrice),
    stock: String(variant.stock ?? 0),
  };
}

/** Returns the parsed payload, or null (after setting `setError`) if the draft is invalid. */
function parseDraft(
  draft: VariantDraft,
  t: AdminTranslator,
  setError: (message: string) => void,
): { color: string; colorHex: string; size: string; extraPrice: number; stock: number } | null {
  const color = draft.color.trim();
  const size = draft.size.trim();
  if (!color || !size) {
    setError(t("variants.errors.colorSizeRequired"));
    return null;
  }
  const colorHex = draft.colorHex.trim();
  if (!HEX_COLOR_PATTERN.test(colorHex)) {
    setError(t("variants.errors.colorCodeInvalid"));
    return null;
  }
  const extraPrice = Number(draft.extraPrice);
  if (!Number.isFinite(extraPrice) || extraPrice < 0) {
    setError(t("variants.errors.extraPriceInvalid"));
    return null;
  }
  const stock = Number(draft.stock);
  if (!Number.isInteger(stock) || stock < 0) {
    setError(t("variants.errors.stockInvalid"));
    return null;
  }
  return { color, colorHex, size, extraPrice, stock };
}

// Color, size, extra price and stock of a product's variants. The inputs edit the stored values
// (colors are stored in English). Disabled until the product has an id, because variants attach
// to a saved product.
export function ProductVariantsEditor({
  productId,
  variants,
  images,
  onChange,
}: ProductVariantsEditorProps) {
  const t = useTranslations("admin");

  if (!productId) {
    return <p className="admin-table__tag">{t("variants.saveProductFirst")}</p>;
  }

  return (
    <div className="admin-variant-editor">
      <div className="admin-table">
        <div className="admin-table__row admin-table__row--variants admin-table__row--head">
          <span>{t("variants.color")}</span>
          <span>{t("variants.size")}</span>
          <span>{t("variants.extraPrice")}</span>
          <span>{t("variants.stock")}</span>
          <span></span>
        </div>
        {variants.map((variant) => (
          <VariantRow
            key={variant.id}
            productId={productId}
            variant={variant}
            images={images.filter((image) => image.variantId === variant.id)}
            onUpdated={(updated) =>
              onChange((list) =>
                list.map((current) => (current.id === updated.id ? updated : current)),
              )
            }
            onDeleted={(variantId) =>
              onChange((list) => list.filter((current) => current.id !== variantId))
            }
          />
        ))}
        {variants.length === 0 && (
          <div className="admin-table__empty">{t("variants.empty")}</div>
        )}
      </div>
      <NewVariantRow
        productId={productId}
        onCreated={(created) => onChange((list) => [...list, created])}
      />
    </div>
  );
}

interface VariantRowProps {
  productId: string;
  variant: ProductVariant;
  images: ProductImage[];
  onUpdated: (updated: ProductVariant) => void;
  onDeleted: (variantId: string) => void;
}

function VariantRow({ productId, variant, images, onUpdated, onDeleted }: VariantRowProps) {
  const t = useTranslations("admin");
  const [draft, setDraft] = useState<VariantDraft>(draftFromVariant(variant));
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [error, setError] = useLocalizedState<string | null>(null);

  function updateDraft<K extends keyof VariantDraft>(key: K, value: VariantDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function handleSave() {
    setError(null);
    const parsed = parseDraft(draft, t, setError);
    if (!parsed) return;

    const token = getAccessToken();
    if (!token) {
      setError(t("common.loginRequired"));
      return;
    }

    // `stock` is the new AVAILABLE stock on the server: send it only when the admin
    // changed that field, so saving color / size / price never overwrites the live stock.
    const { stock, ...rest } = parsed;
    const stockChanged = stock !== (variant.stock ?? 0);
    const payload = stockChanged ? { ...rest, stock } : rest;

    setIsSaving(true);
    try {
      const updated = await updateVariant(productId, variant.id, payload, token);
      onUpdated(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("variants.errors.saveFailed"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDelete() {
    setError(null);
    const token = getAccessToken();
    if (!token) {
      setError(t("common.loginRequired"));
      return;
    }

    setIsDeleting(true);
    try {
      await deleteVariant(productId, variant.id, token);
      onDeleted(variant.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("variants.errors.deleteFailed"));
      setIsDeleting(false);
    }
  }

  return (
    <div className="admin-variant-row-group">
      <div className="admin-table__row admin-table__row--variants admin-table__row--body">
        <div className="admin-variant-row__color">
          <input
            className="admin-form-input"
            value={draft.color}
            onChange={(event) => updateDraft("color", event.target.value)}
            aria-label={t("variants.color")}
          />
          <input
            type="color"
            className="admin-variant-row__color-picker"
            value={draft.colorHex}
            onChange={(event) => updateDraft("colorHex", event.target.value)}
            aria-label={t("variants.colorCode")}
          />
        </div>
        <input
          className="admin-form-input"
          value={draft.size}
          onChange={(event) => updateDraft("size", event.target.value)}
          aria-label={t("variants.size")}
        />
        <input
          className="admin-form-input"
          type="number"
          min="0"
          step="1000"
          value={draft.extraPrice}
          onChange={(event) => updateDraft("extraPrice", event.target.value)}
          aria-label={t("variants.extraPrice")}
        />
        <input
          className="admin-form-input"
          type="number"
          min="0"
          step="1"
          value={draft.stock}
          onChange={(event) => updateDraft("stock", event.target.value)}
          aria-label={t("variants.stock")}
        />
        <div className="admin-variant-row__actions">
          <button
            type="button"
            className="btn btn--outline btn--small"
            onClick={handleSave}
            disabled={isSaving || isDeleting}
          >
            {isSaving ? t("variants.saving") : t("variants.save")}
          </button>
          <button
            type="button"
            className="btn btn--outline btn--small"
            onClick={handleDelete}
            disabled={isSaving || isDeleting}
          >
            {isDeleting ? t("variants.deleting") : t("variants.delete")}
          </button>
        </div>
        {error && <p className="field-error">{error}</p>}
      </div>
      <div className="admin-variant-row__images">
        <ProductImageManager
          productId={productId}
          variantId={variant.id}
          maxCount={5}
          images={images}
          onChange={() => {}}
        />
      </div>
    </div>
  );
}

interface NewVariantRowProps {
  productId: string;
  onCreated: (created: ProductVariant) => void;
}

function NewVariantRow({ productId, onCreated }: NewVariantRowProps) {
  const t = useTranslations("admin");
  const [draft, setDraft] = useState<VariantDraft>(blankDraft());
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useLocalizedState<string | null>(null);

  function updateDraft<K extends keyof VariantDraft>(key: K, value: VariantDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function handleAdd() {
    setError(null);
    const parsed = parseDraft(draft, t, setError);
    if (!parsed) return;

    const token = getAccessToken();
    if (!token) {
      setError(t("common.loginRequired"));
      return;
    }

    setIsSaving(true);
    try {
      const created = await createVariant(productId, parsed, token);
      onCreated(created);
      setDraft(blankDraft());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("variants.errors.addFailed"));
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <div className="admin-variant-row admin-variant-row--new">
      <div className="admin-variant-row__color">
        <input
          className="admin-form-input"
          placeholder={t("variants.color")}
          value={draft.color}
          onChange={(event) => updateDraft("color", event.target.value)}
          aria-label={t("variants.newColor")}
        />
        <input
          type="color"
          className="admin-variant-row__color-picker"
          value={draft.colorHex}
          onChange={(event) => updateDraft("colorHex", event.target.value)}
          aria-label={t("variants.newColorCode")}
        />
      </div>
      <input
        className="admin-form-input"
        placeholder={t("variants.size")}
        value={draft.size}
        onChange={(event) => updateDraft("size", event.target.value)}
        aria-label={t("variants.newSize")}
      />
      <input
        className="admin-form-input"
        type="number"
        min="0"
        step="1000"
        placeholder={t("variants.extraPrice")}
        value={draft.extraPrice}
        onChange={(event) => updateDraft("extraPrice", event.target.value)}
        aria-label={t("variants.newExtraPrice")}
      />
      <input
        className="admin-form-input"
        type="number"
        min="0"
        step="1"
        placeholder={t("variants.stock")}
        value={draft.stock}
        onChange={(event) => updateDraft("stock", event.target.value)}
        aria-label={t("variants.newStock")}
      />
      <button
        type="button"
        className="btn btn--primary btn--small"
        onClick={handleAdd}
        disabled={isSaving}
      >
        {isSaving ? t("variants.adding") : t("variants.add")}
      </button>
      {error && <p className="field-error">{error}</p>}
      <p className="admin-table__tag admin-variant-row__hint">
        {t("variants.addHint")}
      </p>
    </div>
  );
}
