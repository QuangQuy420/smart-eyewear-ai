import { useTranslations } from "next-intl";
import { useState } from "react";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import { GENDER_TARGETS, MATERIAL_TYPES, PRODUCT_SORTS } from "@/lib/labels";
import type { Category } from "@/types/category";
import type {
  Brand,
  FrameShape,
  GenderTarget,
  MaterialType,
  ProductSort,
} from "@/types/product";

interface PriceRange {
  minPrice?: number;
  maxPrice?: number;
}

// Fixed price bands in VND.
const PRICE_RANGES: PriceRange[] = [
  { maxPrice: 1_500_000 },
  { minPrice: 1_500_000, maxPrice: 2_500_000 },
  { minPrice: 2_500_000 },
];

function isActivePriceRange(
  range: PriceRange,
  minPrice: number | undefined,
  maxPrice: number | undefined,
) {
  return range.minPrice === minPrice && range.maxPrice === maxPrice;
}

interface ProductFiltersProps {
  brands: Brand[];
  categories: Category[];
  frameShapes: FrameShape[];
  brandIds: string[];
  categoryId: string | undefined;
  frameShape: FrameShape | undefined;
  materialType: MaterialType | undefined;
  color: string | undefined;
  genderTarget: GenderTarget | undefined;
  sort: ProductSort | undefined;
  minPrice: number | undefined;
  maxPrice: number | undefined;
  onApplyFilters: (filters: ProductFilterValues) => void;
}

interface ProductFilterValues {
  brandIds: string[];
  categoryId: string | undefined;
  frameShape: FrameShape | undefined;
  materialType: MaterialType | undefined;
  color: string | undefined;
  genderTarget: GenderTarget | undefined;
  sort: ProductSort | undefined;
  minPrice: number | undefined;
  maxPrice: number | undefined;
}

export function ProductFilters({
  brands,
  categories,
  frameShapes,
  brandIds,
  categoryId,
  frameShape,
  materialType,
  color,
  genderTarget,
  sort,
  minPrice,
  maxPrice,
  onApplyFilters,
}: ProductFiltersProps) {
  const t = useTranslations("shop.filters");
  const format = useFormatters();
  const labels = useLabels();
  const [isOpen, setIsOpen] = useState(false);
  const [draftFilters, setDraftFilters] = useState<ProductFilterValues>({
    brandIds,
    categoryId,
    frameShape,
    materialType,
    color,
    genderTarget,
    sort,
    minPrice,
    maxPrice,
  });

  function priceRangeLabel({ minPrice: min, maxPrice: max }: PriceRange) {
    if (min === undefined) return t("priceUnder", { max: format.number(max ?? 0) });
    if (max === undefined) return t("priceOver", { min: format.number(min) });
    return t("priceBetween", { min: format.number(min), max: format.number(max) });
  }

  function openFilters() {
    setDraftFilters({
      brandIds,
      categoryId,
      frameShape,
      materialType,
      // The field shows and accepts the name in the user's language; the filter itself always
      // carries the backend's name (see applyFilters).
      color: color && labels.color(color),
      genderTarget,
      sort,
      minPrice,
      maxPrice,
    });
    setIsOpen(true);
  }

  function clearFilters() {
    setDraftFilters({
      brandIds: [],
      categoryId: undefined,
      frameShape: undefined,
      materialType: undefined,
      color: undefined,
      genderTarget: undefined,
      sort: undefined,
      minPrice: undefined,
      maxPrice: undefined,
    });
  }

  function toggleBrand(id: string, checked: boolean) {
    setDraftFilters((current) => ({
      ...current,
      brandIds: checked
        ? [...current.brandIds, id]
        : current.brandIds.filter((brandId) => brandId !== id),
    }));
  }

  function applyFilters() {
    onApplyFilters({
      ...draftFilters,
      color: draftFilters.color && labels.colorValue(draftFilters.color),
    });
    setIsOpen(false);
  }

  return (
    <div className="product-filters">
      <button
        type="button"
        className="product-filters__trigger"
        aria-expanded={isOpen}
        aria-controls="product-filter-panel"
        onClick={openFilters}
      >
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          aria-hidden="true"
        >
          <path d="M4 7h16" />
          <path d="M7 12h10" />
          <path d="M10 17h4" />
        </svg>
        {t("title")}
      </button>

      {isOpen && (
        <section
          id="product-filter-panel"
          className="product-filters__panel"
          role="dialog"
          aria-labelledby="product-filter-heading"
        >
          <div className="product-filters__header">
            <h2 id="product-filter-heading">{t("title")}</h2>
            <button
              type="button"
              className="product-filters__close"
              onClick={() => setIsOpen(false)}
              aria-label={t("close")}
            >
              ×
            </button>
          </div>

          <fieldset className="product-filters__field product-filters__brands">
              <legend>{t("brand")}</legend>
              <div className="product-filters__checkboxes">
                {brands.map((brand) => (
                  <label key={brand.id} className="product-filters__checkbox">
                    <input
                      type="checkbox"
                      checked={draftFilters.brandIds.includes(brand.id)}
                      onChange={(event) => toggleBrand(brand.id, event.target.checked)}
                    />
                    {brand.name}
                  </label>
                ))}
              </div>
          </fieldset>

          <label className="product-filters__field" htmlFor="filter-category">
              <span>{t("category")}</span>
              <select
                id="filter-category"
                value={draftFilters.categoryId ?? ""}
                onChange={(event) =>
                  setDraftFilters((current) => ({
                    ...current,
                    categoryId: event.target.value || undefined,
                  }))
                }
              >
                <option value="">{t("allCategories")}</option>
                {categories.map((category) => (
                  <option key={category.id} value={category.id}>{labels.category(category)}</option>
                ))}
              </select>
          </label>

          <label className="product-filters__field" htmlFor="filter-frame-shape">
              <span>{t("frameShape")}</span>
              <select
                id="filter-frame-shape"
                value={draftFilters.frameShape ?? ""}
                onChange={(event) =>
                  setDraftFilters((current) => ({
                    ...current,
                    frameShape: (event.target.value as FrameShape) || undefined,
                  }))
                }
              >
                <option value="">{t("allFrameShapes")}</option>
                {frameShapes.map((shape) => (
                  <option key={shape} value={shape}>{labels.frameShape(shape)}</option>
                ))}
              </select>
          </label>

          <label className="product-filters__field" htmlFor="filter-material">
              <span>{t("material")}</span>
              <select
                id="filter-material"
                value={draftFilters.materialType ?? ""}
                onChange={(event) =>
                  setDraftFilters((current) => ({
                    ...current,
                    materialType: (event.target.value as MaterialType) || undefined,
                  }))
                }
              >
                <option value="">{t("allMaterials")}</option>
                {MATERIAL_TYPES.map((type) => (
                  <option key={type} value={type}>{labels.materialType(type)}</option>
                ))}
              </select>
          </label>

          <label className="product-filters__field" htmlFor="filter-color">
              <span>{t("color")}</span>
              <input
                id="filter-color"
                type="text"
                list="filter-color-names"
                placeholder={t("colorPlaceholder")}
                value={draftFilters.color ?? ""}
                onChange={(event) =>
                  setDraftFilters((current) => ({
                    ...current,
                    color: event.target.value || undefined,
                  }))
                }
              />
              <datalist id="filter-color-names">
                {labels.colorNames().map((name) => (
                  <option key={name} value={name} />
                ))}
              </datalist>
          </label>

          <label className="product-filters__field" htmlFor="filter-gender">
              <span>{t("gender")}</span>
              <select
                id="filter-gender"
                value={draftFilters.genderTarget ?? ""}
                onChange={(event) =>
                  setDraftFilters((current) => ({
                    ...current,
                    genderTarget: (event.target.value as GenderTarget) || undefined,
                  }))
                }
              >
                <option value="">{t("allGenders")}</option>
                {GENDER_TARGETS.map((gender) => (
                  <option key={gender} value={gender}>{labels.gender(gender)}</option>
                ))}
              </select>
          </label>

          <label className="product-filters__field" htmlFor="filter-price">
              <span>{t("price")}</span>
              <select
                id="filter-price"
                value={PRICE_RANGES.findIndex((range) =>
                  isActivePriceRange(range, draftFilters.minPrice, draftFilters.maxPrice),
                ).toString()}
                onChange={(event) => {
                  const range = PRICE_RANGES[Number(event.target.value)];
                  setDraftFilters((current) => ({
                    ...current,
                    minPrice: range?.minPrice,
                    maxPrice: range?.maxPrice,
                  }));
                }}
              >
                <option value="-1">{t("allPrices")}</option>
                {PRICE_RANGES.map((range, index) => (
                  <option key={index} value={index}>{priceRangeLabel(range)}</option>
                ))}
              </select>
          </label>

          <label className="product-filters__field" htmlFor="filter-sort">
              <span>{t("sort")}</span>
              <select
                id="filter-sort"
                value={draftFilters.sort ?? "newest"}
                onChange={(event) =>
                  setDraftFilters((current) => ({
                    ...current,
                    sort: event.target.value as ProductSort,
                  }))
                }
              >
                {PRODUCT_SORTS.map((option) => (
                  <option key={option} value={option}>{labels.productSort(option)}</option>
                ))}
              </select>
          </label>

          <div className="product-filters__actions">
            <button type="button" className="btn btn--outline" onClick={clearFilters}>
              {t("clear")}
            </button>
            <button type="button" className="btn btn--primary" onClick={applyFilters}>
              {t("apply")}
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
