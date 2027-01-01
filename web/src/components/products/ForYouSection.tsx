"use client";

import { useTranslations } from "next-intl";
import { useForYouRecommendations } from "@/hooks/useForYouRecommendations";
import { ForYouCarousel } from "./ForYouCarousel";

// The "For you" list on the home page (GET /recommendations/for-you). Renders nothing when logged out,
// on error, or with zero items — items start empty, so nothing shows until the fetch resolves
// (no loading spinner pushing the catalog down on every home visit).
export function ForYouSection() {
  const t = useTranslations("shop.recommendation");
  const { items, error } = useForYouRecommendations();

  if (error || items.length === 0) return null;

  return (
    <section className="for-you" aria-labelledby="for-you-heading">
      <ForYouCarousel
        products={items}
        heading={
          <h2 id="for-you-heading" className="for-you__title">
            {t("forYou")}
          </h2>
        }
      />
    </section>
  );
}
