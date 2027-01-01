import { useTranslations } from "next-intl";
import { Suspense } from "react";
import { LoadingState } from "@/components/common/LoadingState";
import { ProductListPage } from "@/components/products/ProductListPage";

export default function Home() {
  const t = useTranslations("shop.product");

  // ProductListPage reads filters via useSearchParams(), which Next.js requires to be
  // wrapped in Suspense so the rest of the route can still be statically rendered.
  return (
    <Suspense fallback={<LoadingState label={t("loading")} />}>
      <ProductListPage />
    </Suspense>
  );
}
