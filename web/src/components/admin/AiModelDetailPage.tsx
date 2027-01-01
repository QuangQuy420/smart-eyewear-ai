"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useCallback, useState, type ReactNode } from "react";
import {
  getFaceShapeModelDetail,
  getFaceShapeModels,
  getPreferenceModelDetail,
  getPreferenceModels,
} from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { labelOr } from "@/components/admin/admin-labels";
import { useChartFormatters } from "@/components/admin/charts/useChartFormatters";
import {
  StatTile,
  canActivateModel,
  formatModelTime,
  formatWeight,
  modelModeNotice,
  useActivateModelVersion,
  useModelInfo,
} from "@/components/admin/AiModelsPage";
import { ModelReportImage } from "@/components/admin/ModelReportImage";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import type { FaceShapeTag } from "@/types/product";
import type {
  AiModelKind,
  DataSplit,
  FaceShapeModelDetail,
  MetricWithCi,
  ModelReportImageRef,
  ModelVersionList,
  PreferenceModelDetail,
  PreferenceTestMetricKey,
} from "@/types/admin-analytics";

interface AiModelDetailPageProps {
  model: AiModelKind;
  version: string;
}

const DATA_SPLITS: DataSplit[] = ["train", "val", "test"];

const PREFERENCE_TEST_ROWS: { label: string; at5: PreferenceTestMetricKey; at10: PreferenceTestMetricKey }[] = [
  { label: "NDCG", at5: "ndcgAt5", at10: "ndcgAt10" },
  { label: "HitRate", at5: "hitRateAt5", at10: "hitRateAt10" },
  { label: "Precision", at5: "precisionAt5", at10: "precisionAt10" },
  { label: "Recall", at5: "recallAt5", at10: "recallAt10" },
];

type ImageGroupKey = "confusion" | "calibration" | "evaluation" | "hybrid" | "other";

// Image groups of the report, by file-name prefix; anything else lands in "other".
const IMAGE_GROUPS: Record<
  AiModelKind,
  { key: ImageGroupKey; test: (name: string) => boolean }[]
> = {
  "face-shape": [
    { key: "confusion", test: (name) => name.startsWith("confusion_") },
    { key: "calibration", test: (name) => name.startsWith("calibration_") },
  ],
  preference: [
    { key: "evaluation", test: (name) => !name.startsWith("hybrid_") },
    { key: "hybrid", test: (name) => name.startsWith("hybrid_") },
  ],
};

// Values of the model card and report in the current language; "—" for a missing value.
function useDetailFormatters() {
  const t = useTranslations("admin");
  const labels = useLabels();
  const format = useFormatters();
  const { count, metric } = useChartFormatters();

  return {
    count,
    metric,
    weight: (value: number) => formatWeight(format, value),
    time: (value: string | null) => formatModelTime(format, value),
    countOrDash: (value: number | null | undefined) =>
      value === null || value === undefined || !Number.isFinite(value) ? "—" : count(value),
    // 0.235 [0.220 – 0.250]; the interval is left out when the service has none.
    metricWithCi: (value: MetricWithCi | null | undefined) => {
      if (!value) return "—";
      const mean = metric(value.mean);
      if (value.ciLow === null || value.ciHigh === null) return mean;
      return `${mean} [${metric(value.ciLow)} – ${metric(value.ciHigh)}]`;
    },
    param: (value: unknown): string => {
      if (value === null || value === undefined) return "—";
      if (typeof value === "number") return format.number(value, { maximumFractionDigits: 4 });
      if (typeof value === "boolean") return t(value ? "aiModelDetail.yes" : "aiModelDetail.no");
      if (typeof value === "string") return value;
      return JSON.stringify(value);
    },
    sizeMb: (value: number | null) =>
      value === null || !Number.isFinite(value)
        ? "—"
        : `${format.number(value, { maximumFractionDigits: 2 })} MB`,
    // "Oval (OVAL)"; a class the web does not know is shown once, as it is.
    faceShape: (shape: string) => {
      const label = labels.faceShape(shape);
      return label === shape ? shape : `${label} (${shape})`;
    },
    // `selection` of the face card: which score picked the exported model.
    selection: (selection: string | null) =>
      selection ? labelOr(t, "aiModelDetail.selectionMethod", selection) : "—",
    faceMethod: (algo: string, name: string | null) =>
      // ML rows keep the name from the report.
      labelOr(t, "aiModelDetail.faceMethod", algo, name ?? algo),
    preferenceModel: (key: string) => labelOr(t, "aiModelDetail.preferenceModel", key),
    preferenceNorm: (norm: string) => labelOr(t, "aiModels.preferenceNorm", norm),
  };
}

function groupImages(model: AiModelKind, images: ModelReportImageRef[]) {
  const groups = IMAGE_GROUPS[model].map((group) => ({
    key: group.key,
    images: images.filter((image) => group.test(image.name)),
  }));
  const grouped = new Set(groups.flatMap((group) => group.images.map((image) => image.name)));
  const others = images.filter((image) => !grouped.has(image.name));
  if (others.length > 0) groups.push({ key: "other", images: others });
  return groups.filter((group) => group.images.length > 0);
}

function DetailSection({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="admin-model-detail__section">
      <h2 className="admin-model-detail__title">{title}</h2>
      {note && <p className="admin-model-detail__note">{note}</p>}
      {children}
    </section>
  );
}

// Key → value list (best params, calibration, library versions, seeds).
function ParamList({ values }: { values: Record<string, unknown> | null }) {
  const { param } = useDetailFormatters();
  const entries = values ? Object.entries(values) : [];
  if (entries.length === 0) return <span>—</span>;
  return (
    <ul className="admin-model-detail__params">
      {entries.map(([key, value]) => (
        <li key={key}>
          <code>{key}</code> = {param(value)}
        </li>
      ))}
    </ul>
  );
}

function InfoList({ rows }: { rows: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="admin-model-detail__info">
      {rows.map((row) => (
        <div key={row.label} className="admin-model-detail__info-row">
          <dt>{row.label}</dt>
          <dd>{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function FeatureList({ names }: { names: string[] }) {
  const t = useTranslations("admin.aiModelDetail");
  return (
    <details className="admin-model-detail__features">
      <summary>{t("featureCount", { count: names.length })}</summary>
      <p>
        {names.map((name) => (
          <code key={name}>{name}</code>
        ))}
      </p>
    </details>
  );
}

function ReportImages({
  model,
  version,
  images,
}: {
  model: AiModelKind;
  version: string;
  images: ModelReportImageRef[];
}) {
  const t = useTranslations("admin.aiModelDetail");
  if (images.length === 0) {
    return <div className="admin-table__empty">{t("noImages")}</div>;
  }
  return (
    <>
      {groupImages(model, images).map((group) => (
        <div key={group.key} className="admin-model-report">
          <h3 className="admin-model-report__title">{t(`imageGroup.${group.key}`)}</h3>
          <div className="admin-model-report__grid">
            {group.images.map((image) => (
              <ModelReportImage key={image.name} model={model} version={version} name={image.name} />
            ))}
          </div>
        </div>
      ))}
    </>
  );
}

function NoReport() {
  const t = useTranslations("admin.aiModelDetail");
  return <div className="admin-table__empty">{t("noReport")}</div>;
}

function BestBadge() {
  const t = useTranslations("admin.aiModelDetail");
  return <span className="admin-status-badge admin-status-badge--active">{t("thisVersion")}</span>;
}

function FaceShapeDetail({ detail }: { detail: FaceShapeModelDetail }) {
  const t = useTranslations("admin.aiModelDetail");
  const tModels = useTranslations("admin.aiModels");
  const labels = useLabels();
  const format = useDetailFormatters();
  const { metrics, trainingData, report } = detail;
  const classes = detail.classes ?? [];

  return (
    <>
      <DetailSection title={t("training.title")}>
        <div className="admin-stats">
          <StatTile label={tModels("algorithm")} value={detail.algorithm ?? "—"} />
          <StatTile label={tModels("trainingDate")} value={format.time(detail.trainedAt)} />
          <StatTile label={t("training.modelSize")} value={format.sizeMb(detail.modelSizeMb)} />
          <StatTile label={t("training.featureSchema")} value={detail.featureSchemaVersion ?? "—"} />
        </div>
        <InfoList
          rows={[
            { label: t("training.estimator"), value: detail.estimator ? <code>{detail.estimator}</code> : "—" },
            { label: t("training.bestParams"), value: <ParamList values={detail.bestParams} /> },
            { label: t("training.calibration"), value: <ParamList values={detail.calibration} /> },
            { label: t("training.selection"), value: format.selection(detail.selection) },
            { label: t("training.classes"), value: classes.map(format.faceShape).join(", ") || "—" },
            { label: t("training.features"), value: <FeatureList names={detail.featureNames ?? []} /> },
            { label: t("training.libraries"), value: <ParamList values={detail.libraryVersions} /> },
            { label: t("training.exportedAt"), value: format.time(detail.createdAt) },
          ]}
        />
      </DetailSection>

      <DetailSection
        title={t("data.title")}
        note={t("data.splitNote")}
      >
        <div className="admin-stats">
          <StatTile label={t("data.images")} value={format.countOrDash(trainingData.nImages)} />
          <StatTile label={t("data.persons")} value={format.countOrDash(trainingData.nPersons)} />
        </div>
        <div className="admin-model-detail__scroll">
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--model-splits admin-table__row--head">
              <span>{t("data.set")}</span>
              <span>{t("data.persons")}</span>
              {classes.map((shape) => (
                <span key={shape}>{labels.faceShape(shape)}</span>
              ))}
              <span>{t("data.totalImages")}</span>
            </div>
            {DATA_SPLITS.map((split) => {
              const counts = trainingData.counts?.[split] ?? {};
              const total = Object.values(counts).reduce<number>((sum, count) => sum + (count ?? 0), 0);
              return (
                <div
                  key={split}
                  className="admin-table__row admin-table__row--model-splits admin-table__row--body"
                >
                  <span className="admin-table__name">{t(`split.${split}`)}</span>
                  <span>{format.countOrDash(trainingData.personsPerSplit?.[split])}</span>
                  {classes.map((shape) => (
                    <span key={shape}>{format.countOrDash(counts[shape as FaceShapeTag])}</span>
                  ))}
                  <span>{format.count(total)}</span>
                </div>
              );
            })}
          </div>
        </div>
      </DetailSection>

      <DetailSection
        title={t("metrics.title")}
        note={t("metrics.faceNote")}
      >
        <div className="admin-stats">
          <StatTile label="Accuracy" value={format.metric(metrics.accuracy)} />
          <StatTile label="Macro-F1" value={format.metric(metrics.macroF1)} />
          <StatTile label={t("metrics.brier")} value={format.metric(metrics.brier)} />
          <StatTile label={t("metrics.testImages")} value={format.countOrDash(metrics.nTest)} />
          <StatTile
            label={t("metrics.cvMacroF1", { folds: metrics.cvFolds ?? "—" })}
            value={format.metric(metrics.cvMacroF1)}
          />
          {metrics.cvMacroF1Calibrated !== null && (
            <StatTile
              label={t("metrics.cvMacroF1Calibrated")}
              value={format.metric(metrics.cvMacroF1Calibrated)}
            />
          )}
        </div>
      </DetailSection>

      <DetailSection title={t("perClass.title")} note={t("perClass.note")}>
        <div className="admin-model-detail__scroll">
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--model-classes admin-table__row--head">
              <span>{t("perClass.faceShape")}</span>
              <span>Precision</span>
              <span>Recall</span>
              <span>F1</span>
              <span>{t("perClass.images")}</span>
            </div>
            {classes.map((shape) => {
              const row = metrics.perClass?.[shape as FaceShapeTag];
              return (
                <div
                  key={shape}
                  className="admin-table__row admin-table__row--model-classes admin-table__row--body"
                >
                  <span className="admin-table__name">{format.faceShape(shape)}</span>
                  <span>{format.metric(row?.precision)}</span>
                  <span>{format.metric(row?.recall)}</span>
                  <span>{format.metric(row?.f1)}</span>
                  <span>{format.countOrDash(row?.support)}</span>
                </div>
              );
            })}
          </div>
        </div>
      </DetailSection>

      <DetailSection
        title={t("comparison.methodsTitle")}
        note={t("comparison.methodsNote")}
      >
        {!report && <NoReport />}
        {report && report.comparison.length === 0 && (
          <div className="admin-table__empty">{t("noComparison")}</div>
        )}
        {report && report.comparison.length > 0 && (
          <div className="admin-model-detail__scroll">
            <div className="admin-table">
              <div className="admin-table__row admin-table__row--face-comparison admin-table__row--head">
                <span>{t("comparison.method")}</span>
                <span>Accuracy</span>
                <span>Macro precision</span>
                <span>Macro recall</span>
                <span>Macro-F1</span>
                <span>Weighted F1</span>
                <span>CV macro-F1</span>
                <span>Brier</span>
              </div>
              {report.comparison.map((row) => (
                <div
                  key={row.algo}
                  className={`admin-table__row admin-table__row--face-comparison admin-table__row--body${
                    row.isBest ? " admin-table__row--best" : ""
                  }`}
                >
                  <span className="admin-model-detail__method">
                    <span className="admin-table__name">{format.faceMethod(row.algo, row.name)}</span>
                    {row.isBest && <BestBadge />}
                  </span>
                  <span>{format.metric(row.accuracy)}</span>
                  <span>{format.metric(row.macroPrecision)}</span>
                  <span>{format.metric(row.macroRecall)}</span>
                  <span>{format.metric(row.macroF1)}</span>
                  <span>{format.metric(row.weightedF1)}</span>
                  <span>{format.metric(row.cvMacroF1)}</span>
                  <span>{format.metric(row.brier)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </DetailSection>

      <DetailSection title={t("reportImages")}>
        {report ? (
          <ReportImages model="face-shape" version={detail.version} images={report.images} />
        ) : (
          <NoReport />
        )}
      </DetailSection>
    </>
  );
}

function PreferenceDetail({ detail }: { detail: PreferenceModelDetail }) {
  const t = useTranslations("admin.aiModelDetail");
  const tModels = useTranslations("admin.aiModels");
  const format = useDetailFormatters();
  const { metrics, trainingData, ranking, report } = detail;

  return (
    <>
      <DetailSection
        title={t("training.title")}
        note={t("training.preferenceNote")}
      >
        <div className="admin-stats">
          <StatTile label={tModels("algorithm")} value={detail.algorithm ?? "—"} />
          <StatTile label={tModels("trainingDate")} value={format.time(detail.trainedAt)} />
          <StatTile label={t("training.modelSize")} value={format.sizeMb(detail.modelSizeMb)} />
          <StatTile label={t("training.featureSchema")} value={detail.featureSchemaVersion ?? "—"} />
        </div>
        <InfoList
          rows={[
            { label: t("training.objective"), value: detail.objective ? <code>{detail.objective}</code> : "—" },
            { label: t("training.labelDefinition"), value: detail.labelDefinition ?? "—" },
            { label: t("training.bestParams"), value: <ParamList values={detail.bestParams} /> },
            { label: t("training.calibration"), value: <ParamList values={detail.calibration} /> },
            { label: t("training.features"), value: <FeatureList names={detail.featureNames} /> },
            {
              label: t("training.usesFaceShape"),
              value: format.param(detail.usesFaceShapeFeatures),
            },
            {
              label: t("training.priceBands"),
              value: detail.priceBandEdges.map((edge) => format.count(edge)).join(" · ") || "—",
            },
            { label: t("training.libraries"), value: <ParamList values={detail.libraryVersions} /> },
          ]}
        />
      </DetailSection>

      <DetailSection title={t("data.title")}>
        <div className="admin-stats">
          <StatTile label={t("data.source")} value={trainingData.source ?? "—"} />
          <StatTile label={t("data.users")} value={format.countOrDash(trainingData.users)} />
          <StatTile label={t("data.products")} value={format.countOrDash(trainingData.items)} />
          <StatTile label={t("data.events")} value={format.countOrDash(trainingData.events)} />
          <StatTile label={t("data.catalogSource")} value={trainingData.catalogSource ?? "—"} />
        </div>
        <InfoList rows={[{ label: t("data.seed"), value: <ParamList values={trainingData.seeds} /> }]} />
      </DetailSection>

      <DetailSection
        title={t("metrics.title")}
        note={t("metrics.preferenceNote")}
      >
        <div className="admin-stats">
          <StatTile label="NDCG@10 (val)" value={format.metric(metrics.valNdcgAt10)} />
          <StatTile label="Brier (val)" value={format.metric(metrics.brierVal)} />
          <StatTile label="Brier (test)" value={format.metric(metrics.brierTest)} />
          <StatTile label={t("metrics.testUsers")} value={format.countOrDash(metrics.nUsers)} />
          <StatTile label="Coverage@10" value={format.metric(metrics.coverageAt10)} />
        </div>
        <div className="admin-model-detail__scroll">
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--model-ranking admin-table__row--head">
              <span>{t("metrics.metric")}</span>
              <span>@5</span>
              <span>@10</span>
            </div>
            {PREFERENCE_TEST_ROWS.map((row) => (
              <div
                key={row.label}
                className="admin-table__row admin-table__row--model-ranking admin-table__row--body"
              >
                <span className="admin-table__name">{row.label}</span>
                <span>{format.metricWithCi(metrics.test?.[row.at5])}</span>
                <span>{format.metricWithCi(metrics.test?.[row.at10])}</span>
              </div>
            ))}
          </div>
        </div>
      </DetailSection>

      <DetailSection
        title={t("ranking.title")}
        note={t("ranking.note")}
      >
        <div className="admin-stats">
          <StatTile label={tModels("alpha")} value={format.weight(ranking.alpha)} />
          <StatTile label={tModels("beta")} value={format.weight(ranking.beta)} />
          <StatTile
            label={tModels("normalization")}
            value={format.preferenceNorm(ranking.preferenceNorm)}
          />
        </div>
      </DetailSection>

      <DetailSection
        title={t("comparison.modelsTitle")}
        note={t("comparison.modelsNote")}
      >
        {!report && <NoReport />}
        {report && report.comparison.length === 0 && (
          <div className="admin-table__empty">{t("noComparison")}</div>
        )}
        {report && report.comparison.length > 0 && (
          <div className="admin-model-detail__scroll">
            <div className="admin-table">
              <div className="admin-table__row admin-table__row--preference-comparison admin-table__row--head">
                <span>{t("comparison.model")}</span>
                <span>NDCG@10 (val)</span>
                <span>NDCG@10 (test)</span>
                <span>HitRate@10 (test)</span>
              </div>
              {report.comparison.map((row) => (
                <div
                  key={row.key}
                  className={`admin-table__row admin-table__row--preference-comparison admin-table__row--body${
                    row.isBest ? " admin-table__row--best" : ""
                  }`}
                >
                  <span className="admin-model-detail__method">
                    <span className="admin-table__name">{format.preferenceModel(row.key)}</span>
                    {row.isBest && <BestBadge />}
                  </span>
                  <span>{format.metric(row.valNdcgAt10)}</span>
                  <span>{format.metricWithCi(row.ndcgAt10)}</span>
                  <span>{format.metricWithCi(row.hitRateAt10)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </DetailSection>

      <DetailSection title={t("reportImages")}>
        {report ? (
          <ReportImages model="preference" version={detail.version} images={report.images} />
        ) : (
          <NoReport />
        )}
      </DetailSection>
    </>
  );
}

// Model-version detail: training info, metrics, comparison table and report images of one version, for presenting the models.
// Loads the version list too: it carries the mode, which decides whether the activate button
// may show (hidden in face rule mode), and the active version. After a switch only the list is
// fetched again, so the detail and its report images are not downloaded a second time.
export function AiModelDetailPage({ model, version }: AiModelDetailPageProps) {
  const t = useTranslations("admin.aiModelDetail");
  const tModels = useTranslations("admin.aiModels");
  const [listReloadKey, setListReloadKey] = useState(0);
  const reloadList = useCallback(() => setListReloadKey((key) => key + 1), []);

  const fetchDetail = useCallback(
    (token: string): Promise<FaceShapeModelDetail | PreferenceModelDetail> =>
      model === "face-shape"
        ? getFaceShapeModelDetail(token, version)
        : getPreferenceModelDetail(token, version),
    [model, version],
  );
  const fetchList = useCallback(
    (token: string): Promise<ModelVersionList<string>> =>
      model === "face-shape" ? getFaceShapeModels(token) : getPreferenceModels(token),
    [model],
  );

  const detail = useModelInfo(fetchDetail, t("loadFailed"));
  const list = useModelInfo(fetchList, tModels("versionsFailed"), listReloadKey);
  const activation = useActivateModelVersion(model, reloadList);

  const mode = list.data?.mode ?? null;
  const isActive = list.data ? list.data.activeVersion === version : (detail.data?.isActive ?? false);
  const notice = mode ? modelModeNotice(model, mode) : null;
  const canActivate = mode !== null && canActivateModel(model, mode);

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t("title")}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <Link href="/admin/ai-models" className="product-detail__back-link">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M19 12H5M12 19l-7-7 7-7" />
          </svg>
          {t("backToList")}
        </Link>

        {detail.isLoading && !detail.data && <LoadingState label={t("loading")} />}
        {!detail.isLoading && detail.error && <ErrorState message={detail.error} />}

        {detail.data && (
          <>
            <div className="admin-model-detail__header">
              <div>
                <div className="admin-model-detail__kind">{tModels(`kind.${model}`)}</div>
                <h1 className="admin-model-detail__version">{detail.data.version}</h1>
              </div>
              <div className="admin-model-detail__actions">
                {isActive && (
                  <span className="admin-status-badge admin-status-badge--active">{tModels("inUse")}</span>
                )}
                {!isActive && canActivate && (
                  <button
                    type="button"
                    className="btn btn--primary"
                    disabled={activation.activatingVersion !== null}
                    onClick={() => void activation.activate(version)}
                  >
                    {activation.activatingVersion === version ? tModels("activating") : tModels("activate")}
                  </button>
                )}
              </div>
            </div>
            {notice && (
              <p className="admin-model-versions__notice">{tModels(`modeNotice.${notice}`)}</p>
            )}
            {list.error && <p className="field-error">{list.error}</p>}
            {activation.error && <p className="field-error">{activation.error}</p>}
            {activation.message && <p role="status">{activation.message}</p>}

            {model === "face-shape" ? (
              <FaceShapeDetail detail={detail.data as FaceShapeModelDetail} />
            ) : (
              <PreferenceDetail detail={detail.data as PreferenceModelDetail} />
            )}
          </>
        )}
      </section>
    </>
  );
}
