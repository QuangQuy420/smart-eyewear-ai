import { useTranslations } from "next-intl";

interface PageSizeSelectProps {
  value: number;
  options: readonly number[];
  onChange: (pageSize: number) => void;
}

// "Show [8] products": items-per-page picker shown next to <Pagination>. Unlike Pagination it
// also renders when there is only one page, so the size can still be changed.
export function PageSizeSelect({ value, options, onChange }: PageSizeSelectProps) {
  const t = useTranslations("common.pagination");

  return (
    <label className="page-size-select">
      {t.rich("pageSize", {
        select: () => (
          <select
            key="select"
            aria-label={t("pageSizeLabel")}
            className="page-size-select__input"
            value={value}
            onChange={(event) => onChange(Number(event.target.value))}
          >
            {options.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        ),
      })}
    </label>
  );
}
