"use client";

import { useLocale, useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import { AddToCartModal } from "@/components/cart/AddToCartModal";
import { ErrorState } from "@/components/common/ErrorState";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { LoadingState } from "@/components/common/LoadingState";
import { ProductReviews } from "@/components/reviews/ProductReviews";
import { WishlistButton } from "@/components/wishlist/WishlistButton";
import { useProductBySlug } from "@/hooks/useProduct";
import { useTrackProductView } from "@/hooks/useTrackProductView";
import { getColorSwatch } from "@/lib/format/color";

interface ProductDetailPageProps {
  slug: string;
}

export function ProductDetailPage({ slug }: ProductDetailPageProps) {
  const t = useTranslations("shop.product");
  const locale = useLocale();
  const format = useFormatters();
  const labels = useLabels();
  const { product, isLoading, error } = useProductBySlug(slug);
  // One VIEW after 2 s on the page. Must run before the early returns below.
  useTrackProductView(product?.id ?? null);
  const [isAddToCartOpen, setIsAddToCartOpen] = useState(false);
  // Which swatch the customer picked, if any — drives which image group is shown below.
  const [selectedColor, setSelectedColor] = useState<string | null>(null);

  // The review button of a completed order links here with `#product-reviews-heading`. The reviews block
  // only mounts after the client fetch, so the browser's own hash scroll finds nothing — scroll
  // once the product has loaded.
  const loadedProductId = product?.id ?? null;
  useEffect(() => {
    if (!loadedProductId || window.location.hash !== "#product-reviews-heading") return;
    document.getElementById("product-reviews-heading")?.scrollIntoView();
  }, [loadedProductId]);

  if (isLoading) return <LoadingState label={t("loadingOne")} />;
  if (error) return <ErrorState message={error} />;
  if (!product) return <ErrorState message={t("notFound")} />;

  const description =
    locale === "vi"
      ? product.descriptionVi || product.description
      : product.description || product.descriptionVi;
  const material = product.materialType
    ? labels.materialType(product.materialType)
    : product.material;

  // One swatch per distinct variant.color, in first-seen order. A variant without a colorHex gets
  // the swatch known for the color name.
  const colors: { color: string; hex: string; isKnown: boolean }[] = [];
  const seenColors = new Set<string>();
  for (const variant of product.variants) {
    if (seenColors.has(variant.color)) continue;
    seenColors.add(variant.color);
    const swatch = variant.colorHex
      ? { hex: variant.colorHex, isKnown: true }
      : getColorSwatch(variant.color);
    colors.push({ color: variant.color, hex: swatch.hex, isKnown: swatch.isKnown });
  }

  // When a color is selected, prefer images belonging to a variant of that color;
  // fall back to the base product's own images (variantId === null) when that variant has none.
  const selectedVariantIds = selectedColor
    ? new Set(
        product.variants
          .filter((variant) => variant.color === selectedColor)
          .map((variant) => variant.id),
      )
    : null;
  const variantImages = selectedVariantIds
    ? product.images.filter(
        (image) => image.variantId !== null && selectedVariantIds.has(image.variantId),
      )
    : [];
  const baseImages = product.images.filter((image) => image.variantId === null);
  const activeImages = variantImages.length > 0 ? variantImages : baseImages;

  const sortedImages = [...activeImages].sort((a, b) => a.sortOrder - b.sortOrder);
  const mainImage = activeImages.find((image) => image.isThumbnail) ?? sortedImages[0];
  const thumbnailImages = sortedImages.filter((image) => image.id !== mainImage?.id);

  return (
    <article aria-labelledby="product-heading" className="product-detail">
      <Link href="/" className="product-detail__back-link">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M19 12H5M12 19l-7-7 7-7" />
        </svg>
        {t("backToCatalog")}
      </Link>

      <div className="product-detail__layout">
        <section aria-label={t("images")} className="product-detail__gallery">
          {sortedImages.length === 0 ? (
            <p>{t("noImages")}</p>
          ) : (
            <>
              {mainImage && (
                <ImageWithFallback
                  src={mainImage.imageUrl}
                  alt={product.name}
                  className="product-detail__main-image"
                  placeholderClassName="product-detail__main-image product-detail__main-image--placeholder"
                />
              )}
              {thumbnailImages.length > 0 && (
                <ul className="product-detail__thumbnails">
                  {thumbnailImages.map((image) => (
                    <li key={image.id}>
                      <ImageWithFallback
                        src={image.imageUrl}
                        alt={product.name}
                        className="product-detail__thumbnail"
                        placeholderClassName="product-detail__thumbnail product-detail__thumbnail--placeholder"
                      />
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>

        <div className="product-detail__info">
          <h1 id="product-heading">{product.name}</h1>
          <p className="product-detail__shape">{labels.frameShape(product.frameShape)}</p>
          <p className="product-detail__price">{format.price(product.basePrice)}</p>
          {description && <p className="product-detail__description">{description}</p>}

          <dl className="product-detail__attributes">
            <dt>{t("brand")}</dt>
            <dd>{product.brand.name}</dd>
            <dt>{t("category")}</dt>
            <dd>{labels.category(product.category)}</dd>
            <dt>{t("gender")}</dt>
            <dd>{labels.gender(product.genderTarget)}</dd>
            {material && (
              <>
                <dt>{t("material")}</dt>
                <dd>{material}</dd>
              </>
            )}
            {product.lensWidthMm != null &&
              product.bridgeWidthMm != null &&
              product.templeLengthMm != null && (
                <>
                  <dt>{t("frameSize")}</dt>
                  <dd>
                    {product.lensWidthMm}-{product.bridgeWidthMm}-{product.templeLengthMm}
                  </dd>
                </>
              )}
          </dl>

          <section aria-label={t("availableColors")}>
            <p className="product-detail__colors-label">{t("frameColor")}</p>
            {colors.length === 0 ? (
              <p>{t("noColors")}</p>
            ) : (
              <ul className="product-detail__swatches">
                {colors.map(({ color, hex, isKnown }) => {
                  const isSelected = color === selectedColor;
                  return (
                    <li key={color} className="swatch-item">
                      <button
                        type="button"
                        className={`swatch swatch--selectable${isSelected ? " swatch--selected" : ""}`}
                        style={{ backgroundColor: hex }}
                        aria-pressed={isSelected}
                        aria-label={labels.color(color)}
                        title={labels.color(color)}
                        onClick={() => setSelectedColor(isSelected ? null : color)}
                      />
                      {!isKnown && <span className="swatch-label">{labels.color(color)}</span>}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          <div className="product-detail__actions">
            <Link
              href={`/products/${product.slug}/try-on`}
              className="btn btn--primary"
            >
              {t("tryOn")}
            </Link>
            <button
              type="button"
              className="btn btn--outline"
              onClick={() => setIsAddToCartOpen(true)}
            >
              {t("addToCart")}
            </button>
            <WishlistButton productId={product.id} className="wishlist-button--large" />
          </div>
        </div>
      </div>

      <ProductReviews productId={product.id} />

      {isAddToCartOpen && (
        <AddToCartModal product={product} onClose={() => setIsAddToCartOpen(false)} />
      )}
    </article>
  );
}
