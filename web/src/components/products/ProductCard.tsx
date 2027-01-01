import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState } from "react";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import { AddToCartModal } from "@/components/cart/AddToCartModal";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { RatingStars } from "@/components/reviews/RatingStars";
import { WishlistButton } from "@/components/wishlist/WishlistButton";
import type { Product } from "@/types/product";

interface ProductCardProps {
  product: Product;
}

export function ProductCard({ product }: ProductCardProps) {
  const t = useTranslations("shop.product");
  const format = useFormatters();
  const labels = useLabels();
  const thumbnail = product.images.find((image) => image.isThumbnail) ?? product.images[0];
  const [isAddToCartOpen, setIsAddToCartOpen] = useState(false);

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
          {product.reviewCount != null && product.reviewCount > 0 && (
            <p className="product-card__rating">
              <RatingStars rating={product.avgRating ?? 0} />
              <span className="product-card__rating-count">({product.reviewCount})</span>
            </p>
          )}
          <p className="product-card__price">{format.price(product.basePrice)}</p>
        </div>
      </Link>
      <div className="product-card__actions">
        <Link
          href={`/products/${product.slug}/try-on`}
          className="btn btn--primary btn--small"
        >
          {t("tryOn")}
        </Link>
        <button
          type="button"
          className="btn btn--outline btn--small"
          onClick={() => setIsAddToCartOpen(true)}
        >
          {t("addToCart")}
        </button>
        <WishlistButton productId={product.id} />
      </div>

      {isAddToCartOpen && (
        <AddToCartModal product={product} onClose={() => setIsAddToCartOpen(false)} />
      )}
    </div>
  );
}
