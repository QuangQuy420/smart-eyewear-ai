"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useStableTranslator } from "@/i18n/useStableTranslator";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { ProductGrid } from "@/components/products/ProductGrid";
import { usePageParam } from "@/hooks/usePageParam";
import { ApiError, getWishlist } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import type { Paginated } from "@/types/api";
import type { Product } from "@/types/product";

const PAGE_SIZE = 12;

// The logged-in user's liked products, newest first. Refetches on
// "wishlist-change" so un-liking a card here drops it from the list.
export function WishlistPage() {
  const t = useTranslations("shop.wishlist");
  const stableT = useStableTranslator();
  const [page, setPage] = usePageParam();
  const [response, setResponse] = useState<Paginated<Product> | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isLoggedOut, setIsLoggedOut] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      const token = getAccessToken();
      if (!token) {
        if (!cancelled) {
          setResponse(null);
          setIsLoggedOut(true);
          setIsLoading(false);
        }
        return;
      }

      setIsLoggedOut(false);
      setIsLoading(true);
      setError(null);
      try {
        const result = await getWishlist(token, { page, limit: PAGE_SIZE });
        if (!cancelled) setResponse(result);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : stableT("shop.wishlist.loadFailed"));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    function handleChange() {
      void run();
    }

    window.addEventListener("wishlist-change", handleChange);
    window.addEventListener("auth-change", handleChange);

    return () => {
      cancelled = true;
      window.removeEventListener("wishlist-change", handleChange);
      window.removeEventListener("auth-change", handleChange);
    };
  }, [page, stableT]);

  const products = response?.data ?? [];

  // Un-liking the last product of a later page leaves it empty: go back to the last page that
  // still has products.
  const emptiedLaterPage =
    !isLoading && !error && response !== null && page > 1 && response.data.length === 0;
  useEffect(() => {
    if (!emptiedLaterPage || !response) return;
    setPage(Math.max(1, Math.min(page - 1, response.meta.totalPages)));
    // Runs once when the page turns out empty; `setPage` is a new function every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [emptiedLaterPage]);

  return (
    <section aria-labelledby="wishlist-heading" className="orders-page">
      <h1 id="wishlist-heading">{t("title")}</h1>

      {isLoading && <LoadingState label={t("loading")} />}
      {!isLoading && error && <ErrorState message={error} />}

      {!isLoading && isLoggedOut && (
        <p className="orders-page__empty">
          {t.rich("logInHint", { link: (chunks) => <Link href="/login">{chunks}</Link> })}
        </p>
      )}

      {!isLoading && !isLoggedOut && !error && products.length === 0 && (
        <p className="orders-page__empty">{t("empty")}</p>
      )}

      {!isLoading && !isLoggedOut && !error && products.length > 0 && (
        <>
          <ProductGrid products={products} />
          {response && (
            <Pagination
              page={page}
              totalPages={response.meta.totalPages}
              onPageChange={setPage}
            />
          )}
        </>
      )}
    </section>
  );
}
