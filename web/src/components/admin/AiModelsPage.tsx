"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  activateFaceShapeModel,
  activatePreferenceModel,
  getFaceShapeModelInfo,
  getFaceShapeModels,
  getPreferenceModelInfo,
  getPreferenceModels,
} from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { labelOr } from "@/components/admin/admin-labels";
import { useChartFormatters } from "@/components/admin/charts/useChartFormatters";
import { useFormatters, type Formatters } from "@/i18n/useFormatters";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";
import type {
  AiModelKind,
  FaceShapeModelInfo,
  ModelVersionItem,
  ModelVersionList,
  PreferenceModelInfo,
} from "@/types/admin-analytics";

interface ModelInfoState<T> {
  data: T | null;
  isLoading: boolean;
  error: string | null;
}

// Loads one model endpoint on its own, so a failing service only breaks its own card. Bump
// `reloadKey` to load it again (after switching the served version): the current `data` stays
// until the new one arrives, so callers show the spinner only while `isLoading && !data`. A
// failed load clears `data`. Also used by AiModelDetailPage, so `fetcher` must keep its identity
// between renders (useCallback). `t` changes with the
// language, which loads again: the backend translates its error messages.
export function useModelInfo<T>(
  fetcher: (token: string) => Promise<T>,
  fallbackError: string,
  reloadKey = 0,
): ModelInfoState<T> {
  const t = useTranslations("admin");
  const [data, setData] = useState<T | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      const token = getAccessToken();
      if (!token) {
        if (!cancelled) {
          setError(t("common.loginRequired"));
          setIsLoading(false);
        }
        return;
      }

      setIsLoading(true);
      setError(null);
      try {
        const result = await fetcher(token);
        if (!cancelled) setData(result);
      } catch (err) {
        if (!cancelled) {
          setData(null);
          setError(err instanceof ApiError ? err.message : fallbackError);
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [fetcher, fallbackError, reloadKey, t]);

  return { data, isLoading, error };
}

interface ActivateModelVersionState {
  activatingVersion: string | null;
  message: string | null;
  error: string | null;
  activate: (version: string) => Promise<void>;
}

// "Use this version": confirm, PUT …/active, then `onSettled` re-fetches what the page shows.
// Called after a failure too: a gateway timeout (504) can hide a switch that did happen. The
// service keeps the old version when the switch fails.
export function useActivateModelVersion(
  model: AiModelKind,
  onSettled: () => void,
): ActivateModelVersionState {
  const t = useTranslations("admin");
  const [activatingVersion, setActivatingVersion] = useState<string | null>(null);
  const [activatedVersion, setActivatedVersion] = useState<string | null>(null);
  const [error, setError] = useLocalizedState<string | null>(null);

  async function activate(version: string) {
    if (!window.confirm(t("aiModels.confirmActivate", { version }))) return;

    setError(null);
    setActivatedVersion(null);
    const token = getAccessToken();
    if (!token) {
      setError(t("common.loginRequired"));
      return;
    }

    setActivatingVersion(version);
    try {
      if (model === "face-shape") {
        await activateFaceShapeModel(token, version);
      } else {
        await activatePreferenceModel(token, version);
      }
      setActivatedVersion(version);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("aiModels.activateFailed"));
    } finally {
      setActivatingVersion(null);
      onSettled();
    }
  }

  const message = activatedVersion
    ? t("aiModels.activated", { version: activatedVersion })
    : null;
  return { activatingVersion, message, error, activate };
}

// Model card timestamps are ISO datetimes ("2026-10-05T04:01:08+00:00") — shown in Vietnam time.
export function formatModelTime(format: Formatters, value: string | null): string {
  if (!value) return "—";
  return Number.isNaN(new Date(value).getTime()) ? value : format.shopDateTime(value);
}

// Configured ranking weight (0.6).
export function formatWeight(format: Formatters, value: number): string {
  return format.number(value, { maximumFractionDigits: 3 });
}

export function StatTile({ label, value }: { label: string; value: string }) {
  return (
    <div className="admin-stat-card">
      <div className="admin-stat-card__label">{label}</div>
      <div className="admin-stat-card__value">{value}</div>
    </div>
  );
}

// The training time comes from the active list item's trainedAt (the run's training time); the
// model-info createdAt (export time) is only the fallback when the list did not load.
interface ModelCardTimes {
  trainedAt: string | null;
  updatedAt: string | null;
}

function ModelTimesNote({ times, objective }: { times: ModelCardTimes; objective?: string }) {
  const t = useTranslations("admin.aiModels");
  const format = useFormatters();
  const parts = [
    objective && t("objective", { objective }),
    t("trainedAt", { date: formatModelTime(format, times.trainedAt) }),
    times.updatedAt && t("lastSwitched", { date: formatModelTime(format, times.updatedAt) }),
  ];
  return <p className="admin-model-card__note">{parts.filter(Boolean).join(" · ")}</p>;
}

function FaceShapeModelCard({ info, times }: { info: FaceShapeModelInfo; times: ModelCardTimes }) {
  const t = useTranslations("admin.aiModels");
  const { metric } = useChartFormatters();

  if (info.method === "rule") {
    return (
      <>
        <p className="admin-model-card__status">
          <span className="admin-status-badge">{t("usingRules")}</span>
        </p>
        <div className="admin-stats">
          <StatTile label={t("version")} value={info.modelVersion} />
          <StatTile label={t("method")} value={t("ruleBased")} />
        </div>
        <p className="admin-model-card__note">
          {t("ruleNote")}
        </p>
      </>
    );
  }

  return (
    <>
      <p className="admin-model-card__status">
        <span className="admin-status-badge admin-status-badge--active">{t("usingMlModel")}</span>
      </p>
      <div className="admin-stats">
        <StatTile label={t("version")} value={info.modelVersion} />
        <StatTile label={t("algorithm")} value={info.algorithm ?? "—"} />
        <StatTile label="Accuracy" value={metric(info.metrics?.accuracy)} />
        <StatTile label="Macro-F1" value={metric(info.metrics?.macroF1)} />
      </div>
      <ModelTimesNote times={{ ...times, trainedAt: times.trainedAt ?? info.createdAt }} />
    </>
  );
}

function PreferenceModelCard({
  info,
  times,
}: {
  info: PreferenceModelInfo;
  times: ModelCardTimes;
}) {
  const t = useTranslations("admin");
  const format = useFormatters();
  const { metric } = useChartFormatters();
  const weights = (
    <div className="admin-stats">
      <StatTile label={t("aiModels.alpha")} value={formatWeight(format, info.alpha)} />
      <StatTile label={t("aiModels.beta")} value={formatWeight(format, info.beta)} />
      <StatTile
        label={t("aiModels.normalization")}
        value={labelOr(t, "aiModels.preferenceNorm", info.preferenceNorm)}
      />
    </div>
  );

  if (!info.loaded) {
    return (
      <>
        <p className="admin-model-card__status">
          <span className="admin-status-badge">{t("aiModels.noModel")}</span>
        </p>
        {weights}
        <p className="admin-model-card__note">{t("aiModels.noModelNote")}</p>
      </>
    );
  }

  return (
    <>
      <p className="admin-model-card__status">
        <span className="admin-status-badge admin-status-badge--active">{t("aiModels.usingModel")}</span>
      </p>
      <div className="admin-stats">
        <StatTile label={t("aiModels.version")} value={info.version ?? "—"} />
        <StatTile label={t("aiModels.algorithm")} value={info.algorithm ?? "—"} />
        <StatTile label="NDCG@10" value={metric(info.metrics?.ndcgAt10)} />
        <StatTile label="HitRate@10" value={metric(info.metrics?.hitRateAt10)} />
      </div>
      {weights}
      <ModelTimesNote
        times={{ ...times, trainedAt: times.trainedAt ?? info.createdAt }}
        objective={info.objective ?? "—"}
      />
    </>
  );
}

// Column headers of the two headline metrics, in API order (headlineMetrics always has 2 entries).
const HEADLINE_METRIC_LABELS: Record<AiModelKind, [string, string]> = {
  "face-shape": ["Accuracy", "Macro-F1"],
  preference: ["NDCG@10", "HitRate@10"],
};

interface ModelVersionsTableProps {
  model: AiModelKind;
  list: ModelVersionList<string>;
  canActivate: boolean;
  activatingVersion: string | null;
  onActivate: (version: string) => void;
}

export function modelDetailHref(model: AiModelKind, version: string): string {
  return `/admin/ai-models/${model}/${encodeURIComponent(version)}`;
}

// Versions of one model. The version column is "Version name", never "Version":
// e2e/tests/admin.spec.ts reads the "Version" stat tile of each card.
function ModelVersionsTable({
  model,
  list,
  canActivate,
  activatingVersion,
  onActivate,
}: ModelVersionsTableProps) {
  const t = useTranslations("admin.aiModels");
  const format = useFormatters();
  const { metric } = useChartFormatters();
  const [firstMetric, secondMetric] = HEADLINE_METRIC_LABELS[model];

  if (list.items.length === 0) {
    return <div className="admin-table__empty">{t("noVersions")}</div>;
  }

  return (
    <div className="admin-model-versions__scroll">
      <div className="admin-table admin-model-versions__table">
        <div className="admin-table__row admin-table__row--model-versions admin-table__row--head">
          <span>{t("versionName")}</span>
          <span>{t("algorithm")}</span>
          <span>{t("trainingDate")}</span>
          <span>{firstMetric}</span>
          <span>{secondMetric}</span>
          <span>{t("actions")}</span>
        </div>
        {list.items.map((item: ModelVersionItem) => (
          <div
            key={item.version}
            className={`admin-table__row admin-table__row--model-versions admin-table__row--body${
              item.isActive ? " admin-table__row--active" : ""
            }`}
          >
            <span className="admin-model-versions__name">
              <Link href={modelDetailHref(model, item.version)} className="admin-table__name">
                {item.version}
              </Link>
              {!item.hasReport && <span className="admin-table__tag">{t("noReport")}</span>}
            </span>
            <span>{item.algorithm ?? "—"}</span>
            <span>{formatModelTime(format, item.trainedAt)}</span>
            <span>{metric(item.headlineMetrics[0]?.value)}</span>
            <span>{metric(item.headlineMetrics[1]?.value)}</span>
            <span className="admin-model-versions__actions">
              {item.isActive && (
                <span className="admin-status-badge admin-status-badge--active">{t("inUse")}</span>
              )}
              {!item.isActive && canActivate && (
                <button
                  type="button"
                  className="btn btn--outline btn--small admin-model-versions__activate"
                  disabled={activatingVersion !== null}
                  onClick={() => onActivate(item.version)}
                >
                  {activatingVersion === item.version ? t("activating") : t("activate")}
                </button>
              )}
              <Link href={modelDetailHref(model, item.version)} className="admin-model-versions__link">
                {t("viewDetails")}
              </Link>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

// Mode notice shown above the versions table (`aiModels.modeNotice.<key>`): rule mode hides the
// activate buttons, popularity mode keeps them (activating a version is how the ranker is turned
// on).
export function modelModeNotice(model: AiModelKind, mode: string): "rule" | "popularity" | null {
  if (model === "face-shape" && mode === "rule") return "rule";
  if (model === "preference" && mode === "popularity") return "popularity";
  return null;
}

export function canActivateModel(model: AiModelKind, mode: string): boolean {
  return !(model === "face-shape" && mode === "rule");
}

interface ModelVersionsSectionProps {
  model: AiModelKind;
  versions: ModelInfoState<ModelVersionList<string>>;
  activation: ActivateModelVersionState;
}

function ModelVersionsSection({ model, versions, activation }: ModelVersionsSectionProps) {
  const t = useTranslations("admin.aiModels");
  const notice = versions.data ? modelModeNotice(model, versions.data.mode) : null;

  return (
    <div className="admin-model-versions">
      <h3 className="admin-model-versions__title">{t("versions")}</h3>
      {activation.error && <p className="field-error">{activation.error}</p>}
      {activation.message && <p role="status">{activation.message}</p>}
      {versions.isLoading && !versions.data && (
        <LoadingState label={t("loadingVersions")} />
      )}
      {!versions.isLoading && versions.error && <ErrorState message={versions.error} />}
      {versions.data && (
        <>
          {notice && (
            <p className="admin-model-versions__notice">{t(`modeNotice.${notice}`)}</p>
          )}
          <ModelVersionsTable
            model={model}
            list={versions.data}
            canActivate={canActivateModel(model, versions.data.mode)}
            activatingVersion={activation.activatingVersion}
            onActivate={(version) => void activation.activate(version)}
          />
        </>
      )}
    </div>
  );
}

function cardTimes(list: ModelVersionList<string> | null): ModelCardTimes {
  const active = list?.items.find((item) => item.isActive) ?? null;
  return { trainedAt: active?.trainedAt ?? null, updatedAt: list?.updatedAt ?? null };
}

// The two AI models served: the face-shape classifier (face-processing-service) and the
// PreferenceScore ranker (recommendation-service). Each card loads independently and lists the
// model's versions; switching one re-fetches that card's info and list. Exactly two
// .admin-model-card blocks (e2e/tests/admin.spec.ts counts them).
export function AiModelsPage() {
  const t = useTranslations("admin.aiModels");
  const [faceReloadKey, setFaceReloadKey] = useState(0);
  const [preferenceReloadKey, setPreferenceReloadKey] = useState(0);
  const reloadFace = useCallback(() => setFaceReloadKey((key) => key + 1), []);
  const reloadPreference = useCallback(() => setPreferenceReloadKey((key) => key + 1), []);

  const faceModel = useModelInfo(
    getFaceShapeModelInfo,
    t("faceInfoFailed"),
    faceReloadKey,
  );
  const faceVersions = useModelInfo<ModelVersionList<string>>(
    getFaceShapeModels,
    t("faceVersionsFailed"),
    faceReloadKey,
  );
  const faceActivation = useActivateModelVersion("face-shape", reloadFace);

  const preferenceModel = useModelInfo(
    getPreferenceModelInfo,
    t("preferenceInfoFailed"),
    preferenceReloadKey,
  );
  const preferenceVersions = useModelInfo<ModelVersionList<string>>(
    getPreferenceModels,
    t("preferenceVersionsFailed"),
    preferenceReloadKey,
  );
  const preferenceActivation = useActivateModelVersion("preference", reloadPreference);

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t("title")}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <div className="admin-model-card">
          <h2 className="admin-model-card__title">{t("kind.face-shape")}</h2>
          {faceModel.isLoading && !faceModel.data && (
            <LoadingState label={t("loadingInfo")} />
          )}
          {!faceModel.isLoading && faceModel.error && <ErrorState message={faceModel.error} />}
          {faceModel.data && (
            <FaceShapeModelCard info={faceModel.data} times={cardTimes(faceVersions.data)} />
          )}
          <ModelVersionsSection
            model="face-shape"
            versions={faceVersions}
            activation={faceActivation}
          />
        </div>

        <div className="admin-model-card">
          <h2 className="admin-model-card__title">{t("kind.preference")}</h2>
          {preferenceModel.isLoading && !preferenceModel.data && (
            <LoadingState label={t("loadingInfo")} />
          )}
          {!preferenceModel.isLoading && preferenceModel.error && (
            <ErrorState message={preferenceModel.error} />
          )}
          {preferenceModel.data && (
            <PreferenceModelCard
              info={preferenceModel.data}
              times={cardTimes(preferenceVersions.data)}
            />
          )}
          <ModelVersionsSection
            model="preference"
            versions={preferenceVersions}
            activation={preferenceActivation}
          />
        </div>
      </section>
    </>
  );
}
