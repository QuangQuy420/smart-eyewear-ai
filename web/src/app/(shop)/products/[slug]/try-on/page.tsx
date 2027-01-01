"use client";

import { useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { ErrorState } from "@/components/common/ErrorState";
import { TryOnPage } from "@/components/tryon/TryOnPage";

export default function ProductTryOn() {
  const t = useTranslations("shop.product");
  const params = useParams<{ slug: string }>();
  const slug = params.slug;

  if (!slug) return <ErrorState message={t("notFound")} />;

  return <TryOnPage slug={slug} />;
}
