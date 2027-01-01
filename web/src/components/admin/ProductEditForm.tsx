"use client";

import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import {
  ApiError,
  createProduct,
  getBrands,
  getCategories,
  updateProduct,
} from "@/lib/api";
import { useLabels } from "@/i18n/useLabels";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";
import {
  FRAME_SHAPES,
  GENDER_TARGETS,
  MATERIAL_TYPES,
} from "@/lib/labels";
import type { Brand } from "@/types/product";
import type { Category } from "@/types/category";
import type {
  FaceShapeTag,
  FrameShape,
  GenderTarget,
  MaterialType,
  Product,
  ProductStatus,
} from "@/types/product";
import { FaceShapeTagPicker } from "./FaceShapeTagPicker";
import { ProductImageManager } from "./ProductImageManager";
import { ProductVariantsEditor } from "./ProductVariantsEditor";
import type { ProductVariant } from "@/types/product";

interface ProductEditFormProps {
  product: Product | null;
}

type MeasurementKey = "lensWidthMm" | "bridgeWidthMm" | "templeLengthMm" | "frameWidthMm";

interface MeasurementField {
  key: MeasurementKey;
  min: number;
  max: number;
}

// Frame measurements in mm (integers) — ranges mirror product-service's CreateProductDto.
const MEASUREMENT_FIELDS: MeasurementField[] = [
  { key: "lensWidthMm", min: 40, max: 65 },
  { key: "bridgeWidthMm", min: 12, max: 26 },
  { key: "templeLengthMm", min: 120, max: 160 },
  { key: "frameWidthMm", min: 110, max: 160 },
];

function toMeasurementInput(value: number | null | undefined): string {
  return value == null ? "" : String(value);
}

interface FormState {
  name: string;
  categoryId: string;
  brandId: string;
  frameShape: FrameShape;
  genderTarget: GenderTarget;
  material: string;
  materialType: MaterialType | "";
  lensWidthMm: string;
  bridgeWidthMm: string;
  templeLengthMm: string;
  frameWidthMm: string;
  basePrice: string;
  description: string;
  descriptionVi: string;
  faceFitNote: string;
  faceShapes: FaceShapeTag[];
  status: ProductStatus;
}

function blankForm(): FormState {
  return {
    name: "",
    categoryId: "",
    brandId: "",
    frameShape: "ROUND",
    genderTarget: "UNISEX",
    material: "",
    materialType: "",
    lensWidthMm: "",
    bridgeWidthMm: "",
    templeLengthMm: "",
    frameWidthMm: "",
    basePrice: "",
    description: "",
    descriptionVi: "",
    faceFitNote: "",
    faceShapes: [],
    status: "PUBLISHED",
  };
}

function formFromProduct(product: Product): FormState {
  return {
    name: product.name,
    categoryId: product.category.id,
    brandId: product.brand.id,
    frameShape: product.frameShape,
    genderTarget: product.genderTarget,
    material: product.material ?? "",
    materialType: product.materialType ?? "",
    lensWidthMm: toMeasurementInput(product.lensWidthMm),
    bridgeWidthMm: toMeasurementInput(product.bridgeWidthMm),
    templeLengthMm: toMeasurementInput(product.templeLengthMm),
    frameWidthMm: toMeasurementInput(product.frameWidthMm),
    basePrice: String(product.basePrice),
    description: product.description ?? "",
    descriptionVi: product.descriptionVi ?? "",
    faceFitNote: product.faceFitNote ?? "",
    faceShapes: product.faceShapes,
    // Keep the real status (a DRAFT stays DRAFT unless the admin toggles it).
    status: product.status,
  };
}

// Shared create/edit form. The inputs edit the stored values, which are English except
// `descriptionVi`. `product === null` means "create" (isNew); otherwise the form is prefilled for edit.
export function ProductEditForm({ product }: ProductEditFormProps) {
  const t = useTranslations("admin");
  const labels = useLabels();
  const router = useRouter();
  const isNew = product === null;

  const [form, setForm] = useState<FormState>(product ? formFromProduct(product) : blankForm());
  // Once a new product is created, further image uploads attach to this id (uploads need an
  // existing product — see ProductImageManager). Starts as the existing product's id in edit mode.
  const [savedProductId, setSavedProductId] = useState<string | null>(product?.id ?? null);
  // Same "needs an existing product" constraint as image uploads — see ProductVariantsEditor.
  const [variants, setVariants] = useState<ProductVariant[]>(product?.variants ?? []);

  const [categories, setCategories] = useState<Category[]>([]);
  const [brands, setBrands] = useState<Brand[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useLocalizedState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function loadOptions() {
      try {
        // Select options: ask for the API max so every category/brand shows up.
        const [categoryPage, brandPage] = await Promise.all([
          getCategories({ limit: 100 }),
          getBrands({ limit: 100 }),
        ]);
        if (cancelled) return;
        const categoryList = categoryPage.data;
        const brandList = brandPage.data;
        setCategories(categoryList);
        setBrands(brandList);
        // Default the selects to the first available option once loaded, for the create form.
        setForm((current) => ({
          ...current,
          categoryId: current.categoryId || categoryList[0]?.id || "",
          brandId: current.brandId || brandList[0]?.id || "",
        }));
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : t("productForm.errors.optionsFailed"));
        }
      }
    }
    void loadOptions();
    return () => {
      cancelled = true;
    };
  }, [t, setError]);

  function updateField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function toggleStatus() {
    setForm((current) => ({
      ...current,
      status: current.status === "PUBLISHED" ? "ARCHIVED" : "PUBLISHED",
    }));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const basePrice = Number(form.basePrice);
    if (!form.name.trim()) {
      setError(t("productForm.errors.nameRequired"));
      return;
    }
    if (!form.categoryId || !form.brandId) {
      setError(t("productForm.errors.categoryBrandRequired"));
      return;
    }
    if (!Number.isFinite(basePrice) || basePrice <= 0) {
      setError(t("productForm.errors.priceInvalid"));
      return;
    }

    // Empty = not entered (null); otherwise a whole number within the field's range.
    const measurements = {} as Record<MeasurementKey, number | null>;
    for (const field of MEASUREMENT_FIELDS) {
      const raw = form[field.key].trim();
      if (!raw) {
        measurements[field.key] = null;
        continue;
      }
      const value = Number(raw);
      if (!Number.isInteger(value) || value < field.min || value > field.max) {
        setError(
          t("productForm.errors.measurementInvalid", {
            label: t(`productForm.measurement.${field.key}`),
            min: field.min,
            max: field.max,
          }),
        );
        return;
      }
      measurements[field.key] = value;
    }

    const basePayload = {
      name: form.name.trim(),
      categoryId: form.categoryId,
      brandId: form.brandId,
      frameShape: form.frameShape,
      genderTarget: form.genderTarget,
      material: form.material.trim() || null,
      materialType: form.materialType || null,
      ...measurements,
      basePrice,
      description: form.description.trim() || null,
      descriptionVi: form.descriptionVi.trim() || null,
      faceFitNote: form.faceFitNote.trim() || null,
      faceShapes: form.faceShapes,
    };

    const token = getAccessToken();
    if (!token) {
      setError(t("common.loginRequired"));
      return;
    }

    setIsSubmitting(true);
    try {
      if (savedProductId) {
        // Send `status` only when the admin changed it, so saving other fields never moves a
        // product between DRAFT / PUBLISHED / ARCHIVED.
        const statusChanged = form.status !== product?.status;
        await updateProduct(
          savedProductId,
          statusChanged ? { ...basePayload, status: form.status } : basePayload,
          token,
        );
        router.push("/admin/products");
      } else {
        const created = await createProduct({ ...basePayload, status: form.status }, token);
        setSavedProductId(created.id);
        // Stay on the new product's edit page so variants and images can be added.
        router.replace(`/admin/products/${created.id}/edit`);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("productForm.errors.saveFailed"));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <>
      <header className="admin-form-header">
        <a href="/admin/products" className="admin-form-header__back">
          {t("productForm.backToList")}
        </a>
        <div className="admin-form-header__actions">
          <button
            type="button"
            className="btn btn--outline"
            onClick={() => router.push("/admin/products")}
          >
            {t("productForm.cancel")}
          </button>
          <button type="submit" form="product-edit-form" className="btn btn--primary" disabled={isSubmitting}>
            {isSubmitting ? t("productForm.saving") : t("productForm.save")}
          </button>
        </div>
      </header>

      <form id="product-edit-form" className="admin-form" onSubmit={handleSubmit}>
        <div className="admin-form__title">
          {isNew ? t("productForm.newTitle") : t("productForm.editTitle")}
        </div>
        <div className="admin-form__subtitle">
          {isNew
            ? t("productForm.newSubtitle")
            : t("productForm.editSubtitle", { name: product.name })}
        </div>

        {error && <p className="field-error">{error}</p>}

        <div className="admin-form__layout">
          <div className="admin-form__images">
            <div className="admin-image-slots">
              <div className="admin-form-card__title">{t("productForm.imagesTitle")}</div>
              {!savedProductId && (
                <p className="admin-table__tag">{t("productForm.saveBeforeImages")}</p>
              )}
              <ProductImageManager
                productId={savedProductId}
                variantId={null}
                maxCount={8}
                images={product?.images.filter((image) => image.variantId === null) ?? []}
                onChange={() => {}}
              />
            </div>
          </div>

          <div className="admin-form__fields">
            <div className="admin-form-card">
              <div className="admin-form-card__title">{t("productForm.basicTitle")}</div>

              <label className="admin-form-field" htmlFor="product-name">
                {t("productForm.name")}
              </label>
              <input
                id="product-name"
                className="admin-form-input"
                value={form.name}
                onChange={(event) => updateField("name", event.target.value)}
              />

              <div className="admin-form-row">
                <div>
                  <label className="admin-form-field" htmlFor="product-category">
                    {t("productForm.category")}
                  </label>
                  <select
                    id="product-category"
                    className="admin-form-select"
                    value={form.categoryId}
                    onChange={(event) => updateField("categoryId", event.target.value)}
                  >
                    {categories.map((category) => (
                      <option key={category.id} value={category.id}>
                        {labels.category(category)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="admin-form-field" htmlFor="product-brand">
                    {t("productForm.brand")}
                  </label>
                  <select
                    id="product-brand"
                    className="admin-form-select"
                    value={form.brandId}
                    onChange={(event) => updateField("brandId", event.target.value)}
                  >
                    {brands.map((brand) => (
                      <option key={brand.id} value={brand.id}>
                        {brand.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="admin-form-row">
                <div>
                  <label className="admin-form-field" htmlFor="product-shape">
                    {t("productForm.frameShape")}
                  </label>
                  <select
                    id="product-shape"
                    className="admin-form-select"
                    value={form.frameShape}
                    onChange={(event) =>
                      updateField("frameShape", event.target.value as FrameShape)
                    }
                  >
                    {FRAME_SHAPES.map((shape) => (
                      <option key={shape} value={shape}>
                        {labels.frameShape(shape)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="admin-form-field" htmlFor="product-price">
                    {t("productForm.price")}
                  </label>
                  <input
                    id="product-price"
                    type="number"
                    min="0"
                    step="1000"
                    className="admin-form-input"
                    value={form.basePrice}
                    onChange={(event) => updateField("basePrice", event.target.value)}
                  />
                </div>
              </div>

              <div className="admin-form-row">
                <div>
                  <label className="admin-form-field" htmlFor="product-gender">
                    {t("productForm.gender")}
                  </label>
                  <select
                    id="product-gender"
                    className="admin-form-select"
                    value={form.genderTarget}
                    onChange={(event) =>
                      updateField("genderTarget", event.target.value as GenderTarget)
                    }
                  >
                    {GENDER_TARGETS.map((gender) => (
                      <option key={gender} value={gender}>
                        {labels.gender(gender)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="admin-form-field" htmlFor="product-material">
                    {t("productForm.material")}
                  </label>
                  <input
                    id="product-material"
                    className="admin-form-input"
                    value={form.material}
                    onChange={(event) => updateField("material", event.target.value)}
                  />
                </div>
              </div>

              <div className="admin-form-row">
                <div>
                  <label className="admin-form-field" htmlFor="product-material-type">
                    {t("productForm.materialType")}
                  </label>
                  <select
                    id="product-material-type"
                    className="admin-form-select"
                    value={form.materialType}
                    onChange={(event) =>
                      updateField("materialType", event.target.value as MaterialType | "")
                    }
                  >
                    <option value="">{t("productForm.notSelected")}</option>
                    {MATERIAL_TYPES.map((type) => (
                      <option key={type} value={type}>
                        {labels.materialType(type)}
                      </option>
                    ))}
                  </select>
                </div>
                <div />
              </div>

              <label className="admin-form-field" htmlFor="product-description">
                {t("productForm.description")}
              </label>
              <textarea
                id="product-description"
                className="admin-form-textarea"
                rows={4}
                value={form.description}
                onChange={(event) => updateField("description", event.target.value)}
              />

              <label className="admin-form-field" htmlFor="product-description-vi">
                {t("productForm.descriptionVi")}
              </label>
              <p id="product-description-vi-hint" className="admin-form-card__status-hint">
                {t("productForm.descriptionViHint")}
              </p>
              <textarea
                id="product-description-vi"
                className="admin-form-textarea"
                rows={4}
                lang="vi"
                aria-describedby="product-description-vi-hint"
                value={form.descriptionVi}
                onChange={(event) => updateField("descriptionVi", event.target.value)}
              />

              <label className="admin-form-field" htmlFor="product-fit-note">
                {t("productForm.faceFitNote")}
              </label>
              <input
                id="product-fit-note"
                className="admin-form-input"
                value={form.faceFitNote}
                onChange={(event) => updateField("faceFitNote", event.target.value)}
              />
            </div>

            <div className="admin-form-card">
              <div className="admin-form-card__title">{t("productForm.measurementsTitle")}</div>
              <div className="admin-form-row admin-form-row--wrap">
                {MEASUREMENT_FIELDS.map((field) => (
                  <div key={field.key}>
                    <label className="admin-form-field" htmlFor={`product-${field.key}`}>
                      {t("productForm.measurementLabel", {
                        label: t(`productForm.measurement.${field.key}`),
                        min: field.min,
                        max: field.max,
                      })}
                    </label>
                    <input
                      id={`product-${field.key}`}
                      type="number"
                      min={field.min}
                      max={field.max}
                      step="1"
                      className="admin-form-input"
                      value={form[field.key]}
                      onChange={(event) => updateField(field.key, event.target.value)}
                    />
                  </div>
                ))}
              </div>
            </div>

            <div className="admin-form-card">
              <div className="admin-form-card__title">{t("productForm.faceShapes")}</div>
              <FaceShapeTagPicker
                selected={form.faceShapes}
                onChange={(next) => updateField("faceShapes", next)}
              />
            </div>

            <div className="admin-form-card">
              <div className="admin-form-card__title">{t("productForm.variantsTitle")}</div>
              <ProductVariantsEditor
                productId={savedProductId}
                variants={variants}
                images={product?.images ?? []}
                onChange={setVariants}
              />
            </div>

            <div className="admin-form-card admin-form-card--status">
              <div>
                <div className="admin-form-card__status-label">{t("productForm.saleStatus")}</div>
                <div className="admin-form-card__status-hint">
                  {form.status === "DRAFT"
                    ? t("productForm.draftHint")
                    : t("productForm.saleHint")}
                </div>
              </div>
              <button
                type="button"
                className={`admin-toggle${form.status === "PUBLISHED" ? " admin-toggle--on" : ""}`}
                onClick={toggleStatus}
                aria-pressed={form.status === "PUBLISHED"}
                aria-label={t("productForm.saleStatus")}
              >
                <span className="admin-toggle__knob" />
              </button>
            </div>
          </div>
        </div>
      </form>
    </>
  );
}
