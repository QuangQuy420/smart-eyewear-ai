"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { useWishlist } from "@/hooks/useWishlist";
import { ApiError } from "@/lib/api";

interface WishlistButtonProps {
  productId: string;
  className?: string;
}

// Heart toggle for a product card / the detail page. Disabled while its own request is in flight so
// a quick double click can't like-then-unlike.
export function WishlistButton({ productId, className }: WishlistButtonProps) {
  const t = useTranslations("shop.wishlist");
  const { isLiked, toggle } = useWishlist();
  const [isPending, setIsPending] = useState(false);
  const [error, setError] = useLocalizedState<string | null>(null);
  const liked = isLiked(productId);

  async function handleClick() {
    setIsPending(true);
    setError(null);
    try {
      await toggle(productId);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("updateFailed"));
    } finally {
      setIsPending(false);
    }
  }

  return (
    <button
      type="button"
      className={`wishlist-button${liked ? " wishlist-button--active" : ""}${className ? ` ${className}` : ""}`}
      aria-pressed={liked}
      aria-label={t("button")}
      title={error ?? t(liked ? "remove" : "add")}
      onClick={() => void handleClick()}
      disabled={isPending}
    >
      <span aria-hidden="true">{liked ? "♥" : "♡"}</span>
    </button>
  );
}
