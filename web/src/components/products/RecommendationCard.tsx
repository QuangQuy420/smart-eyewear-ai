"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { AddToCartModal } from "@/components/cart/AddToCartModal";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { WishlistButton } from "@/components/wishlist/WishlistButton";
import { ApiError, getProductById } from "@/lib/api";
import type { Product } from "@/types/product";
import type { RecommendedProduct } from "@/types/recommendation";

interface RecommendationCardProps {
  product: RecommendedProduct;
  // Present only on the face-analysis page (RecommendationPreview → RecommendationGrid), where a
  // second action draws the frame onto the local preview photo of a fresh analysis (the photo is
  // never stored, so history items don't pass this). There the primary action is adding to the cart.
  // Without it, the card has the same three actions as ProductCard (AR, add to cart, wishlist).
  onTryOnPhoto?: (product: RecommendedProduct) => void;
  // Debug view (`?debug=1`, read by RecommendationGrid): Preference/FaceFit score bars.
  showScores?: boolean;
}

const MAX_REASONS = 2;

function ScoreBar({ label, value }: { label: string; value: number }) {
  const percent = Math.round(Math.min(Math.max(value, 0), 1) * 100);
  return (
    <div className="recommendation-score">
      <span className="recommendation-score__label">{label}</span>
      <span className="recommendation-score__track" aria-hidden="true">
        <span className="recommendation-score__fill" style={{ width: `${percent}%` }} />
      </span>
      <span className="recommendation-score__value">{percent}%</span>
    </div>
  );
}

// Same card-style layout as ProductCard, but built for RecommendedProduct's narrower shape
// (no genderTarget/category/variants — recommendation-service only returns what a card needs
// plus the ranking scores), so ProductCard itself isn't reused directly.
export function RecommendationCard({
  product,
  onTryOnPhoto,
  showScores = false,
}: RecommendationCardProps) {
  const t = useTranslations("shop.recommendation");
  const productText = useTranslations("shop.product");
  const common = useTranslations("common");
  const format = useFormatters();
  const labels = useLabels();
  const thumbnail = product.images.find((image) => image.isThumbnail) ?? product.images[0];
  const reasons = product.reasons.slice(0, MAX_REASONS);

  // AddToCartModal needs variants (for color/size selection), which RecommendedProduct doesn't
  // carry — fetch the full Product on demand when the user actually asks to add to cart, rather
  // than widening recommendation-service's response for every recommendation just for this.
  const [fullProduct, setFullProduct] = useState<Product | null>(null);
  const [isAddToCartOpen, setIsAddToCartOpen] = useState(false);
  const [isFetchingProduct, setIsFetchingProduct] = useState(false);
  const [fetchError, setFetchError] = useLocalizedState<string | null>(null);

  async function handleAddToCartClick() {
    setFetchError(null);
    if (fullProduct) {
      setIsAddToCartOpen(true);
      return;
    }
    setIsFetchingProduct(true);
    try {
      const fetched = await getProductById(product.id);
      setFullProduct(fetched);
      setIsAddToCartOpen(true);
    } catch (err) {
      setFetchError(err instanceof ApiError ? err.message : common("errors.loadProduct"));
    } finally {
      setIsFetchingProduct(false);
    }
  }

  return (
    <div className="product-card">
      <Link href={`/products/${product.slug}`} className="product-card__link">
        {thumbnail ? (
          <ImageWithFallback
            src={thumbnail.imageUrl}
            alt={product.name}
            className="product-card__image"
            placeholderClassName="product-card__image product-card__image--placeholder"
          />
        ) : (
          <div className="product-card__image product-card__image--placeholder" />
        )}
        <div className="product-card__body">
          <h3 className="product-card__name">{product.name}</h3>
          <p className="product-card__shape">{labels.frameShape(product.frameShape)}</p>
          <p className="product-card__price">{format.price(product.basePrice)}</p>
        </div>
      </Link>
      {reasons.length > 0 && (
        <ul className="recommendation-reasons" aria-label={t("reasons")}>
          {reasons.map((reason) => (
            <li key={reason} className="recommendation-reasons__chip">
              {reason}
            </li>
          ))}
        </ul>
      )}
      {showScores && (
        <div className="recommendation-scores">
          <ScoreBar label="Preference" value={product.preferenceScore} />
          <ScoreBar label="FaceFit" value={product.faceFitScore} />
        </div>
      )}
      <div className="product-card__actions">
        {onTryOnPhoto ? (
          <>
            <button
              type="button"
              className="btn btn--outline btn--small"
              onClick={() => onTryOnPhoto(product)}
            >
              {t("tryOnPhoto")}
            </button>
            <button
              type="button"
              className="btn btn--primary btn--small"
              onClick={handleAddToCartClick}
              disabled={isFetchingProduct}
            >
              {isFetchingProduct ? common("loading") : productText("addToCart")}
            </button>
          </>
        ) : (
          <>
            <Link href={`/products/${product.slug}/try-on`} className="btn btn--primary btn--small">
              {productText("tryOn")}
            </Link>
            <button
              type="button"
              className="btn btn--outline btn--small"
              onClick={handleAddToCartClick}
              disabled={isFetchingProduct}
            >
              {isFetchingProduct ? common("loading") : productText("addToCart")}
            </button>
            <WishlistButton productId={product.id} />
          </>
        )}
      </div>
      {fetchError && (
        <p role="alert" className="error-state">
          {fetchError}
        </p>
      )}

      {isAddToCartOpen && fullProduct && (
        <AddToCartModal product={fullProduct} onClose={() => setIsAddToCartOpen(false)} />
      )}
    </div>
  );
}
