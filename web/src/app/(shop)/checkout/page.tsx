import { useTranslations } from "next-intl";
import { Suspense } from "react";
import { LoadingState } from "@/components/common/LoadingState";
import { CheckoutPage } from "@/components/cart/CheckoutPage";

export default function Checkout() {
  const t = useTranslations("shop.checkout");

  // CheckoutPage reads the selected variantIds via useSearchParams(), which Next.js requires to
  // be wrapped in Suspense so the rest of the route can still be statically rendered (same
  // pattern as the root page wrapping ProductListPage).
  return (
    <Suspense fallback={<LoadingState label={t("loading")} />}>
      <CheckoutPage />
    </Suspense>
  );
}
