"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { useLabels } from "@/i18n/useLabels";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { usePageParam } from "@/hooks/usePageParam";
import { useRecommendations } from "@/hooks/useRecommendations";
import type { FaceShapeTag } from "@/types/product";
import { RecommendationGrid } from "./RecommendationGrid";

const FACE_SHAPE_VALUES: FaceShapeTag[] = ["OVAL", "ROUND", "SQUARE", "HEART", "DIAMOND", "OBLONG"];

function isFaceShapeTag(value: string | null): value is FaceShapeTag {
  return value !== null && (FACE_SHAPE_VALUES as string[]).includes(value);
}

// Reads the face shape to recommend for from a URL query param (?faceShape=OVAL), set by the
// "View all matching frames" link on FaceAnalysisPage. Shareable/bookmarkable like
// ProductListPage's filter params.
export function RecommendationsPage() {
  const t = useTranslations("shop.recommendation");
  const labels = useLabels();
  const searchParams = useSearchParams();
  const faceShapeParam = searchParams.get("faceShape");
  const [page, setPage] = usePageParam();
  const { items, meta, isLoading, error, recommend } = useRecommendations();

  useEffect(() => {
    if (isFaceShapeTag(faceShapeParam)) {
      void recommend(faceShapeParam, page);
    }
  }, [faceShapeParam, page, recommend]);

  if (!isFaceShapeTag(faceShapeParam)) {
    return (
      <section aria-labelledby="recommendations-heading" className="face-analysis">
        <h1 id="recommendations-heading" className="face-analysis__title">
          {t("title")}
        </h1>
        <ErrorState message={t("unknownFaceShape")} />
      </section>
    );
  }

  return (
    <section aria-labelledby="recommendations-heading" className="face-analysis">
      <p className="face-analysis__eyebrow">{t("eyebrow")}</p>
      <h1 id="recommendations-heading" className="face-analysis__title">
        {t("titleForShape", { faceShape: labels.faceShape(faceShapeParam) })}
      </h1>
      <p className="face-analysis__subtitle">{t("subtitle")}</p>

      {isLoading && <LoadingState label={t("loading")} />}
      {!isLoading && error && <ErrorState message={error} />}
      {!isLoading && !error && items.length === 0 && (
        <p className="product-grid__empty">{t("empty")}</p>
      )}
      {!isLoading && !error && items.length > 0 && <RecommendationGrid products={items} />}
      {!isLoading && !error && meta && (
        <Pagination page={page} totalPages={meta.totalPages} onPageChange={setPage} />
      )}
    </section>
  );
}
