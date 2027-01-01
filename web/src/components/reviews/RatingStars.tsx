import { useTranslations } from "next-intl";
import { useFormatters } from "@/i18n/useFormatters";

interface RatingStarsProps {
  rating: number;
  className?: string;
}

// Read-only 5-star row (rounded to the nearest whole star) with the exact value for screen readers.
export function RatingStars({ rating, className }: RatingStarsProps) {
  const t = useTranslations("common");
  const format = useFormatters();
  const filled = Math.round(rating);
  return (
    <span
      className={`rating-stars${className ? ` ${className}` : ""}`}
      role="img"
      aria-label={t("rating", { rating: format.number(rating, { maximumFractionDigits: 1 }) })}
    >
      {"★".repeat(filled)}
      <span className="rating-stars__empty">{"★".repeat(5 - filled)}</span>
    </span>
  );
}
