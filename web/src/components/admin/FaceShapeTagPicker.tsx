import { useTranslations } from "next-intl";
import { useLabels } from "@/i18n/useLabels";
import { FACE_SHAPE_TAGS } from "@/lib/labels";
import type { FaceShapeTag } from "@/types/product";

interface FaceShapeTagPickerProps {
  selected: FaceShapeTag[];
  onChange: (next: FaceShapeTag[]) => void;
}

// Toggle buttons for all 6 face shapes of the backend enum.
export function FaceShapeTagPicker({ selected, onChange }: FaceShapeTagPickerProps) {
  const t = useTranslations("admin");
  const labels = useLabels();

  function toggle(tag: FaceShapeTag) {
    const isSelected = selected.includes(tag);
    onChange(isSelected ? selected.filter((t) => t !== tag) : [...selected, tag]);
  }

  return (
    <div className="admin-face-shape-tags" role="group" aria-label={t("productForm.faceShapes")}>
      {FACE_SHAPE_TAGS.map((tag) => {
        const isSelected = selected.includes(tag);
        return (
          <button
            key={tag}
            type="button"
            className={`admin-face-shape-tag${isSelected ? " admin-face-shape-tag--active" : ""}`}
            aria-pressed={isSelected}
            onClick={() => toggle(tag)}
          >
            {labels.faceShape(tag)}
          </button>
        );
      })}
    </div>
  );
}
