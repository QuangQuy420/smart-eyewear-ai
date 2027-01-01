"use client";

import { useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { ErrorState } from "@/components/common/ErrorState";
import { ProductDetailPage } from "@/components/products/ProductDetailPage";

export default function ProductDetail() {
  const t = useTranslations("shop.product");
  const params = useParams<{ slug: string }>();
  const slug = params.slug;

  if (!slug) return <ErrorState message={t("notFound")} />;

  return <ProductDetailPage slug={slug} />;
}
