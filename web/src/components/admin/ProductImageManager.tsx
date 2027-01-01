"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import {
  ApiError,
  deleteProductImage,
  setProductImageThumbnail,
  uploadProductImage,
} from "@/lib/api";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import type { ProductImage } from "@/types/product";

interface ProductImageManagerProps {
  productId: string | null;
  // null manages the base product's own image group; a variant id manages that variant's own
  // image group — the two groups are independent (see product-service's per-(productId,
  // variantId) sortOrder/limit grouping).
  variantId: string | null;
  images: ProductImage[];
  maxCount: number;
  onChange: (next: ProductImage[]) => void;
}

// Renders the current images of one group (append-only, never replaced), each with its own "set as
// main image" and "delete" actions, plus a multi-file upload input that uploads sequentially and stops client-side
// once `maxCount` is reached. Disabled until `productId` exists — uploads attach to an existing
// product/variant, a brand-new one has no id yet.
export function ProductImageManager({
  productId,
  variantId,
  images,
  maxCount,
  onChange,
}: ProductImageManagerProps) {
  const t = useTranslations("admin");
  const [imageList, setImageList] = useState<ProductImage[]>(images);
  const [isUploading, setIsUploading] = useState(false);
  const [busyImageId, setBusyImageId] = useState<string | null>(null);
  const [error, setError] = useLocalizedState<string | null>(null);
  // Next upload is the product's try-on PNG (kind=TRY_ON). Only offered for the base product's
  // group — the try-on image is product-level (at most one per product, see product-service).
  const [isTryOnUpload, setIsTryOnUpload] = useState(false);
  const canUploadTryOn = variantId === null;

  const isFull = imageList.length >= maxCount;

  async function handleFileChange(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (files.length === 0 || !productId) return;

    const token = getAccessToken();
    if (!token) {
      setError(t("common.loginRequired"));
      return;
    }

    setError(null);
    setIsUploading(true);
    let count = imageList.length;
    let blocked = false;
    try {
      for (const file of files) {
        if (count >= maxCount) {
          blocked = true;
          break;
        }
        const kind = isTryOnUpload ? "TRY_ON" : undefined;
        const uploaded = await uploadProductImage(
          productId,
          file,
          token,
          variantId ?? undefined,
          kind,
        );
        count += 1;
        setImageList((current) => {
          // Mirror the backend: a new TRY_ON image demotes the previous one to GALLERY.
          const demoted =
            uploaded.kind === "TRY_ON"
              ? current.map((image) =>
                  image.kind === "TRY_ON" ? { ...image, kind: "GALLERY" as const } : image,
                )
              : current;
          const next = [...demoted, uploaded];
          onChange(next);
          return next;
        });
      }
      setIsTryOnUpload(false);
      if (blocked) {
        setError(t("productImages.limitBlocked", { max: maxCount }));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("productImages.uploadFailed"));
    } finally {
      setIsUploading(false);
    }
  }

  async function handleSetThumbnail(imageId: string) {
    if (!productId) return;
    const token = getAccessToken();
    if (!token) {
      setError(t("common.loginRequired"));
      return;
    }

    setError(null);
    setBusyImageId(imageId);
    try {
      await setProductImageThumbnail(productId, imageId, token);
      setImageList((current) => {
        const next = current.map((image) => ({ ...image, isThumbnail: image.id === imageId }));
        onChange(next);
        return next;
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("productImages.setThumbnailFailed"));
    } finally {
      setBusyImageId(null);
    }
  }

  async function handleDelete(imageId: string) {
    if (!productId) return;
    const token = getAccessToken();
    if (!token) {
      setError(t("common.loginRequired"));
      return;
    }

    setError(null);
    setBusyImageId(imageId);
    try {
      await deleteProductImage(productId, imageId, token);
      setImageList((current) => {
        const next = current.filter((image) => image.id !== imageId);
        onChange(next);
        return next;
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("productImages.deleteFailed"));
    } finally {
      setBusyImageId(null);
    }
  }

  return (
    <div className="product-image-manager">
      {imageList.length > 0 && (
        <ul className="product-image-manager__grid">
          {imageList.map((image) => (
            <li key={image.id} className="product-image-manager__item">
              <ImageWithFallback
                src={image.imageUrl}
                alt={t("productImages.alt")}
                className="product-image-manager__image"
                placeholderClassName="product-image-manager__image product-image-manager__image--placeholder"
              />
              {image.isThumbnail && (
                <span className="product-image-manager__badge">{t("productImages.thumbnail")}</span>
              )}
              {image.kind === "TRY_ON" && (
                <span className="product-image-manager__badge product-image-manager__badge--try-on">
                  {t("productImages.tryOn")}
                </span>
              )}
              <div className="product-image-manager__actions">
                <button
                  type="button"
                  className="btn btn--outline btn--small"
                  onClick={() => handleSetThumbnail(image.id)}
                  disabled={image.isThumbnail || busyImageId === image.id}
                >
                  {t("productImages.setThumbnail")}
                </button>
                <button
                  type="button"
                  className="btn btn--outline btn--small"
                  onClick={() => handleDelete(image.id)}
                  disabled={busyImageId === image.id}
                >
                  {t("productImages.delete")}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {canUploadTryOn && (
        <label className="product-image-manager__try-on">
          <input
            type="checkbox"
            checked={isTryOnUpload}
            disabled={!productId || isUploading || isFull}
            onChange={(event) => setIsTryOnUpload(event.target.checked)}
          />
          {t("productImages.tryOnUpload")}
        </label>
      )}

      <label
        className={`product-image-manager__upload${
          !productId || isUploading || isFull ? " product-image-manager__upload--disabled" : ""
        }`}
      >
        <span>{isUploading ? t("productImages.uploading") : t("productImages.upload")}</span>
        <input
          type="file"
          accept={isTryOnUpload ? "image/png" : "image/jpeg,image/png,image/webp"}
          multiple={!isTryOnUpload}
          disabled={!productId || isUploading || isFull}
          onChange={handleFileChange}
          aria-label={t("productImages.upload")}
        />
      </label>
      {isFull && (
        <p className="admin-table__tag">{t("productImages.limitReached", { max: maxCount })}</p>
      )}
      {error && <p className="field-error">{error}</p>}
    </div>
  );
}
