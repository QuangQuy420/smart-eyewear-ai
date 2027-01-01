import { useTranslations } from "next-intl";
import { useMemo } from "react";
import { MESSAGES, type Messages } from "./messages";

type LabelGroup = keyof Messages["labels"];

const normalize = (text: string) => text.trim().toLowerCase();

// Display names of backend enum values and seeded vocabulary (messages/<locale>/labels.json).
// An unknown value is shown as it is.
export function useLabels() {
  const t = useTranslations("labels");

  return useMemo(() => {
    const label = (group: LabelGroup, value: string): string => {
      const key = `${group}.${value}` as Parameters<typeof t.has>[0];
      return t.has(key) ? t(key as never) : value;
    };
    const of = (group: LabelGroup) => (value: string) => label(group, value);
    return {
      frameShape: of("frameShape"),
      faceShape: of("faceShape"),
      gender: of("gender"),
      materialType: of("materialType"),
      productSort: of("productSort"),
      orderStatus: of("orderStatus"),
      paymentStatus: of("paymentStatus"),
      paymentMethod: of("paymentMethod"),
      sagaStage: of("sagaStage"),
      sagaLevel: of("sagaLevel"),
      sagaRowStatus: of("sagaRowStatus"),
      sagaService: (service: string | null) => (service ? label("sagaService", service) : "—"),
      // Seeded categories by slug; one created in the admin area keeps its own name.
      category: (category: { slug: string; name: string }) => {
        const translated = label("category", category.slug);
        return translated === category.slug ? category.name : translated;
      },
      // product-service stores the color as English free text.
      color: (name: string) => {
        const key = name.trim().toLowerCase().replace(/ /g, "_");
        const translated = label("color", key);
        return translated === key ? name : translated;
      },
      // Every color name in the current language, for suggestions.
      colorNames: () =>
        Object.keys(MESSAGES.en.labels.color).map((key) => label("color", key)),
      // The reverse of `color`, for text typed by the user: the backend's own name. Text that is
      // not a known color is returned as it is.
      colorValue: (text: string) => {
        const entry = Object.entries(MESSAGES.en.labels.color).find(
          ([key]) => normalize(label("color", key)) === normalize(text),
        );
        return entry ? entry[1] : text.trim();
      },
      modelReportImage: (fileName: string) => {
        const name = fileName.replace(/\.png$/, "");
        const translated = label("modelReportImage", name);
        return translated === name ? fileName : translated;
      },
      cartUnavailable: (reason: string | null, availableStock: number | null) => {
        if (reason === "INSUFFICIENT_STOCK" && availableStock !== null) {
          return t("cartUnavailable.onlyLeft", { count: availableStock });
        }
        return reason ? label("cartUnavailable", reason) : t("cartUnavailable.unknown");
      },
    };
  }, [t]);
}

export type Labels = ReturnType<typeof useLabels>;
