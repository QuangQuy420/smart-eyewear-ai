import { useTranslations } from "next-intl";

interface LoadingStateProps {
  label?: string;
}

export function LoadingState({ label }: LoadingStateProps) {
  const t = useTranslations("common");
  return (
    <p role="status" className="loading-state">
      {label ?? t("loading")}
    </p>
  );
}
