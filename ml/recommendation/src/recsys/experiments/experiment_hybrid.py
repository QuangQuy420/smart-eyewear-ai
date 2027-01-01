"""Step `make experiment-hybrid`: PreferenceScore alone vs PreferenceScore + FaceFit.

Nothing is trained or tuned on test here. Scores every (user, candidate) row of the val groups
(1 positive + 20 sampled negatives, selection only) and of the full-ranking test
(`eval_candidates`) with:

- `pref` = `app.ml.preference.predict_preference` of the exported model (`--model-dir`),
  normalized per group by `app.ml.hybrid.normalize_preference` (`none` | `rank`);
- `fit` = `app.ml.face_fit.face_fit(probs, frame_shape)`, frame shape from the `p_shape_*`
  one-hot; `probs` per face scenario: `true` = one-hot of the persona's shape, `noisy_soft` /
  `noisy_hard` = probabilities / argmax one-hot of a real AI-1 test image of that shape
  (`recsys.experiments.face_noise`, `N_NOISE_DRAWS` seeded draws per user, a user's metric = mean over draws);
- `final(alpha)` = `app.ml.hybrid.final_score(pref, fit, alpha, 1 - alpha)` for the alpha grid
  (alpha = 1 is `pref_only`, alpha = 0 is `facefit_only`; norm `none` also gets a fine grid near
  1), `facefit_filter` = `pref + 2 * [fit >= 0.5]` and one `popularity` reference row.

Metrics (ties by `product_id`): P/R/HR/NDCG @5 and @10 with 95% user-bootstrap CI,
`mean_facefit@10` (FaceFit of the top 10 with the TRUE shape), `diversity@10` (1 - sum of squared
frame-shape shares in the top 10) and `coverage@10`; segments = all users, gamma low / mid / high,
true face shape. `(norm*, alpha*)` = argmax of the val NDCG@10 (all users, `noisy_soft`); the
paired bootstrap vs `pref_only` runs on test per scenario.

Writes `reports/hybrid/{results_val.csv, results_test.csv, results.json, SUMMARY.md}` and
`reports/hybrid/figures/*.png`.
"""
from __future__ import annotations

import argparse
import csv
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.ml import face_fit as face_fit_module
from app.ml import features, hybrid, preference
from app.schemas.recommend import FrameShape
from recsys.experiments import face_noise
from recsys.s3_training import baselines, metrics
from recsys.common import DATASET_META_JSON, fail, read_json, write_json
from recsys.s3_training.train import feature_matrix, load_split

TOP_K = 10
N_BOOTSTRAP = 1000
N_NOISE_DRAWS = 20
FIT_FILTER_MIN = 0.5
FILTER_BONUS = 2.0
GAMMA_LOW, GAMMA_HIGH = 0.33, 0.66
SCENARIOS: tuple[str, ...] = ("true", "noisy_soft", "noisy_hard")
SELECTION_SCENARIO = "noisy_soft"
SELECTION_METRIC = f"ndcg@{TOP_K}"
COARSE_ALPHAS: tuple[float, ...] = tuple(round(i / 10, 3) for i in range(11))
FINE_ALPHAS: tuple[float, ...] = tuple(round(0.9 + i / 100, 3) for i in range(11)) + (0.995, 0.999)
# The service default before this experiment: raw preference, alpha 0.6 / beta 0.4.
SERVICE_BEFORE = ("none", 0.6)
EXTRA_METRICS: tuple[str, ...] = (f"mean_facefit@{TOP_K}", f"diversity@{TOP_K}")
SERVICE_METRICS: tuple[str, ...] = (SELECTION_METRIC, f"hitrate@{TOP_K}", f"mean_facefit@{TOP_K}")
COVERAGE = f"coverage@{TOP_K}"
FRAME_SHAPES: tuple[FrameShape, ...] = tuple(FrameShape)
MODEL_FILE = "model.json"
MODEL_CARD = "model_card.json"
# Categorical slots 1-4 (fixed order) of the dataviz reference palette, light surface (= evaluate.py).
SERIES_COLORS = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100")
INK, MUTED, GRID = "#1f1f1e", "#6b6a64", "#e4e3dd"
SCENARIO_NAMES = {"true": "true shape", "noisy_soft": "noisy, soft probs", "noisy_hard": "noisy, hard label"}

# (scenario, norm, config, alpha); popularity uses ("-", "-", "popularity", None).
Key = tuple[str, str, str, float | None]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset-dir", type=Path, default=Path("data/sim/dataset"))
    parser.add_argument("--personas", type=Path, default=Path("data/sim/personas.parquet"))
    parser.add_argument(
        "--model-dir", type=Path, default=Path("../../recommendation-service/models/preference/v1-sim-20261110-xgbrank")
    )
    parser.add_argument(
        "--face-probabilities",
        type=Path,
        default=Path("../face-shape/reports/runs/v2-full-real-20261005/test_probabilities_svm.csv"),
    )
    parser.add_argument("--reports-dir", type=Path, default=Path("reports/hybrid"))
    parser.add_argument("--seed", type=int, default=42, help="noise draws + bootstrap seed")
    # Product decision: the service default is reported next to the val-selected config.
    parser.add_argument("--service-norm", choices=hybrid.PREFERENCE_NORMS, default="rank", help="service PREFERENCE_NORM")
    parser.add_argument("--service-alpha", type=float, default=0.6, help="service RANK_ALPHA (RANK_BETA = 1 - alpha)")
    return parser


# --- configurations -------------------------------------------------------------------------


def alphas_for(norm: str) -> list[float]:
    """Coarse grid for both norms; norm `none` adds the fine grid near 1 (raw preference ~ 0.01)."""
    if norm == "none":
        return sorted(set(COARSE_ALPHAS) | set(FINE_ALPHAS))
    return list(COARSE_ALPHAS)


def config_name(alpha: float) -> str:
    if alpha == 1.0:
        return "pref_only"
    if alpha == 0.0:
        return "facefit_only"
    return "final"


def final_key(scenario: str, norm: str, alpha: float) -> Key:
    return (scenario, norm, config_name(alpha), alpha)


def select_config(val_curve: Mapping[tuple[str, float], float], exclude_pref_only: bool = False) -> tuple[str, float]:
    """`(norm, alpha)` with the highest val score; ties -> larger alpha, then norm `none`."""
    candidates = [(norm, alpha) for norm, alpha in val_curve if not (exclude_pref_only and alpha == 1.0)]
    if not candidates:
        raise ValueError("no configuration to select from")
    return max(candidates, key=lambda item: (round(val_curve[item], 10), item[1], item[0] == "none"))


# --- scoring --------------------------------------------------------------------------------


def fit_table(prob_rows: np.ndarray) -> np.ndarray:
    """(m, 6) face probabilities in `face_noise.FACE_SHAPES` order -> (m, 8) FaceFit per frame shape,
    computed by the service's `face_fit`."""
    table = np.empty((len(prob_rows), len(FRAME_SHAPES)), dtype=np.float64)
    for i, row in enumerate(prob_rows):
        probs = face_noise.as_probs(row)
        for j, frame in enumerate(FRAME_SHAPES):
            table[i, j] = face_fit_module.face_fit(probs, frame)
    return table


def one_hot_fit_table() -> np.ndarray:
    """(6, 8) FaceFit of the one-hot face shapes (service `one_hot`), rows in `FACE_SHAPES` order."""
    table = np.empty((len(face_noise.FACE_SHAPES), len(FRAME_SHAPES)), dtype=np.float64)
    for i, shape in enumerate(face_noise.FACE_SHAPES):
        probs = face_fit_module.one_hot(shape)
        for j, frame in enumerate(FRAME_SHAPES):
            table[i, j] = face_fit_module.face_fit(probs, frame)
    return table


def normalize_per_group(values: np.ndarray, group_pos: np.ndarray, mode: str) -> np.ndarray:
    """`hybrid.normalize_preference` applied inside every ranking group (one candidate list)."""
    out = np.empty(len(values), dtype=np.float64)
    order = np.argsort(group_pos, kind="stable")
    bounds = np.flatnonzero(np.diff(group_pos[order])) + 1
    for rows in np.split(order, bounds):
        out[rows] = hybrid.normalize_preference(values[rows], mode)
    return out


def final_scores(pref: np.ndarray, fit: np.ndarray, alpha: float) -> np.ndarray:
    return hybrid.final_score(pref, fit, alpha, round(1.0 - alpha, 3))


def filter_scores(pref: np.ndarray, fit: np.ndarray) -> np.ndarray:
    """Suitable frames (FaceFit >= 0.5) strictly first, preference order inside each block."""
    return pref + FILTER_BONUS * (fit >= FIT_FILTER_MIN)


@dataclass
class Split:
    """One split's rows; groups (= users) addressed by position `0..n_groups-1`."""

    name: str
    group_pos: np.ndarray
    users: np.ndarray  # (G,) user_id per group position
    labels: np.ndarray
    product_codes: np.ndarray  # int codes in product_id order (= the tie-break order)
    n_products: int
    frame_idx: np.ndarray  # index into FRAME_SHAPES
    pref: dict[str, np.ndarray]  # norm -> per-row preference
    popularity: np.ndarray
    fit: dict[str, np.ndarray] = field(default_factory=dict)  # scenario -> (D, n_rows)

    @property
    def n_groups(self) -> int:
        return len(self.users)


def frame_shape_index(frame: pd.DataFrame) -> np.ndarray:
    onehot = frame[[f"p_shape_{shape.value}" for shape in FRAME_SHAPES]].to_numpy(dtype=np.float64)
    if not np.all(onehot.sum(axis=1) == 1.0):
        raise ValueError("every row needs exactly one p_shape_* flag")
    return np.argmax(onehot, axis=1)


def load_scored_split(dataset_dir: Path, split: str, booster: Any, calibration: Mapping[str, Any]) -> Split:
    frame = load_split(dataset_dir, split)
    group_ids, group_pos = np.unique(frame["group_id"].to_numpy(), return_inverse=True)
    users = frame.groupby("group_id", sort=True)["user_id"].first().reindex(group_ids).to_numpy()
    if frame.groupby("group_id")["user_id"].nunique().max() != 1:
        raise ValueError(f"{split}: a group spans several users")
    product_ids, product_codes = np.unique(frame["product_id"].astype(str).to_numpy(), return_inverse=True)
    pref = preference.predict_preference(booster, calibration, feature_matrix(frame))
    return Split(
        name=split,
        group_pos=group_pos,
        users=users,
        labels=frame["label"].to_numpy(dtype=np.int64),
        product_codes=product_codes,
        n_products=len(product_ids),
        frame_idx=frame_shape_index(frame),
        pref={norm: normalize_per_group(pref, group_pos, norm) for norm in hybrid.PREFERENCE_NORMS},
        popularity=baselines.popularity_score(frame),
    )


def scenario_fits(split: Split, true_idx: np.ndarray, draws: pd.DataFrame, probs: face_noise.FaceProbabilities) -> dict[str, np.ndarray]:
    """Per scenario a (n_draws, n_rows) FaceFit matrix (`true` has one draw)."""
    onehot_table = one_hot_fit_table()
    soft_table = fit_table(probs.probs)
    hard_table = onehot_table[np.argmax(probs.probs, axis=1)]
    images = draws.loc[split.users].to_numpy()  # (G, D)
    row_images = images[split.group_pos].T  # (D, n_rows)
    return {
        "true": onehot_table[true_idx[split.group_pos], split.frame_idx][None, :],
        "noisy_soft": soft_table[row_images, split.frame_idx[None, :]],
        "noisy_hard": hard_table[row_images, split.frame_idx[None, :]],
    }


@dataclass
class Result:
    per_user: pd.DataFrame  # index = group position, metric columns (mean over draws)
    coverage: dict[str, float]  # segment -> mean coverage@10 over draws


def evaluate_scores(split: Split, scores: np.ndarray, n_catalog: int, segments: Mapping[str, np.ndarray]) -> Result:
    """Ranking metrics + FaceFit/diversity/coverage of a (n_draws, n_rows) score matrix; draws are
    ranked in one batch (group id = draw * G + group) and averaged per user."""
    scores = np.atleast_2d(scores)
    n_draws, n_rows = scores.shape
    n_groups = split.n_groups
    combined = (np.arange(n_draws)[:, None] * n_groups + split.group_pos[None, :]).ravel()
    labels = np.tile(split.labels, n_draws)
    products = np.tile(split.product_codes, n_draws)
    flat = scores.ravel()
    per_user = metrics.per_user_metrics(combined, labels, flat, products).reindex(np.arange(n_draws * n_groups))

    top = metrics.top_k(combined, flat, products, TOP_K)
    top_group = top["group_id"].to_numpy()
    top_rows = top["row"].to_numpy() % n_rows
    count = np.bincount(top_group, minlength=n_draws * n_groups).astype(np.float64)
    true_fit = split.fit["true"][0]
    per_user[f"mean_facefit@{TOP_K}"] = np.bincount(top_group, weights=true_fit[top_rows], minlength=n_draws * n_groups) / count
    shape_counts = np.bincount(
        top_group * len(FRAME_SHAPES) + split.frame_idx[top_rows], minlength=n_draws * n_groups * len(FRAME_SHAPES)
    ).reshape(-1, len(FRAME_SHAPES))
    per_user[f"diversity@{TOP_K}"] = 1.0 - ((shape_counts / count[:, None]) ** 2).sum(axis=1)

    columns = list(per_user.columns)
    averaged = pd.DataFrame(per_user.to_numpy().reshape(n_draws, n_groups, -1).mean(axis=0), columns=columns)
    averaged = averaged[averaged[SELECTION_METRIC].notna()]

    presence = np.zeros((n_draws * n_groups, split.n_products), dtype=bool)
    presence[top_group, split.product_codes[top_rows]] = True
    presence = presence.reshape(n_draws, n_groups, split.n_products)
    coverage = {
        name: float(presence[:, mask, :].any(axis=1).sum(axis=1).mean() / n_catalog) for name, mask in segments.items()
    }
    return Result(per_user=averaged, coverage=coverage)


def run_split(split: Split, n_catalog: int, segments: Mapping[str, np.ndarray]) -> dict[Key, Result]:
    results: dict[Key, Result] = {}
    for scenario in SCENARIOS:
        fit = split.fit[scenario]
        for norm in hybrid.PREFERENCE_NORMS:
            pref = split.pref[norm][None, :]
            for alpha in alphas_for(norm):
                results[final_key(scenario, norm, alpha)] = evaluate_scores(split, final_scores(pref, fit, alpha), n_catalog, segments)
            results[(scenario, norm, "facefit_filter", None)] = evaluate_scores(split, filter_scores(pref, fit), n_catalog, segments)
        print(f"{split.name}: scenario {scenario} done")
    results[("-", "-", "popularity", None)] = evaluate_scores(split, split.popularity, n_catalog, segments)
    return results


# --- segments / tables ----------------------------------------------------------------------


def gamma_segment(gamma: np.ndarray) -> np.ndarray:
    return np.where(gamma < GAMMA_LOW, "gamma_low", np.where(gamma > GAMMA_HIGH, "gamma_high", "gamma_mid"))


def segment_masks(users: np.ndarray, personas: pd.DataFrame) -> dict[str, np.ndarray]:
    gamma = gamma_segment(personas.loc[users, "gamma"].to_numpy(dtype=np.float64))
    shapes = personas.loc[users, "face_shape"].astype(str).to_numpy()
    masks = {"all": np.ones(len(users), dtype=bool)}
    for name in ("gamma_low", "gamma_mid", "gamma_high"):
        masks[name] = gamma == name
    for shape in face_noise.FACE_SHAPES:
        masks[f"face_{shape.value}"] = shapes == shape.value
    return masks


def table_rows(results: Mapping[Key, Result], segments: Mapping[str, np.ndarray], seed: int) -> list[list[str]]:
    """Long-format CSV rows: scenario, norm, config, alpha, segment, metric, mean, ci_low, ci_high, n_users."""
    rows: list[list[str]] = []
    for (scenario, norm, config, alpha), result in results.items():
        alpha_text = "" if alpha is None else f"{alpha:.3f}"
        for segment, mask in segments.items():
            per_user = result.per_user[result.per_user.index.isin(np.flatnonzero(mask))]
            n_users = str(len(per_user))
            for metric, cell in metrics.bootstrap_ci(per_user, N_BOOTSTRAP, seed).items():
                values = [f"{cell[key]:.6f}" for key in ("mean", "ci_low", "ci_high")]
                rows.append([scenario, norm, config, alpha_text, segment, metric, *values, n_users])
            rows.append([scenario, norm, config, alpha_text, segment, COVERAGE, f"{result.coverage[segment]:.6f}", "", "", n_users])
    return rows


def write_rows(rows: Sequence[Sequence[str]], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["scenario", "norm", "config", "alpha", "segment", "metric", "mean", "ci_low", "ci_high", "n_users"])
        writer.writerows(rows)


def cells_of(rows: Sequence[Sequence[str]]) -> dict[tuple[str, ...], dict[str, Any]]:
    """`(scenario, norm, config, alpha, segment, metric) -> {mean, ci_low, ci_high, n_users}`."""
    out: dict[tuple[str, ...], dict[str, Any]] = {}
    for row in rows:
        out[tuple(row[:6])] = {
            "mean": float(row[6]),
            "ci_low": float(row[7]) if row[7] else None,
            "ci_high": float(row[8]) if row[8] else None,
            "n_users": int(row[9]),
        }
    return out


def alpha_text(alpha: float) -> str:
    return f"{alpha:.3f}"


def mean_metric(result: Result, metric: str = SELECTION_METRIC, mask: np.ndarray | None = None) -> float:
    per_user = result.per_user if mask is None else result.per_user[result.per_user.index.isin(np.flatnonzero(mask))]
    return float(per_user[metric].mean())


def curve(results: Mapping[Key, Result], scenario: str, mask: np.ndarray | None = None, metric: str = SELECTION_METRIC) -> dict[tuple[str, float], float]:
    return {
        (norm, alpha): mean_metric(results[final_key(scenario, norm, alpha)], metric, mask)
        for norm in hybrid.PREFERENCE_NORMS
        for alpha in alphas_for(norm)
    }


def paired_keys(results: Mapping[Key, Result], key_a: Key, key_b: Key, mask: np.ndarray, seed: int) -> dict[str, float]:
    """Paired bootstrap of per-user NDCG@10: `key_a` minus `key_b` on the users in `mask`."""
    a = results[key_a].per_user[SELECTION_METRIC]
    b = results[key_b].per_user[SELECTION_METRIC]
    users = a.index.intersection(b.index)
    users = users[np.isin(users, np.flatnonzero(mask))]
    out = metrics.paired_bootstrap(a.loc[users].to_numpy(), b.loc[users].to_numpy(), N_BOOTSTRAP, seed)
    out.update({"reference": float(b.loc[users].mean()), "config": float(a.loc[users].mean()), "n_users": int(len(users))})
    return out


def paired(results: Mapping[Key, Result], scenario: str, norm: str, alpha: float, mask: np.ndarray, seed: int) -> dict[str, float]:
    """Paired bootstrap of per-user NDCG@10: `final(norm, alpha)` minus `pref_only` (same norm)."""
    out = paired_keys(results, final_key(scenario, norm, alpha), final_key(scenario, norm, 1.0), mask, seed)
    out["compared"] = f"{config_name(alpha)}(norm={norm}, alpha={alpha_text(alpha)}) - pref_only"
    out["pref_only"] = out.pop("reference")
    return out


def service_default_block(
    val: Mapping[Key, Result],
    test: Mapping[Key, Result],
    test_masks: Mapping[str, np.ndarray],
    service: tuple[str, float],
    selected: tuple[str, float],
    seed: int,
) -> dict[str, Any]:
    """The product-chosen service config per scenario: val/test NDCG@10, HR@10,
    mean FaceFit@10, paired test vs `pref_only` and vs the val-selected config, gamma deltas."""
    norm, alpha = service
    gamma_segments = ("gamma_low", "gamma_mid", "gamma_high")
    out: dict[str, Any] = {"norm": norm, "alpha": alpha, "beta": round(1.0 - alpha, 3), "scenarios": {}}
    for scenario in SCENARIOS:
        key = final_key(scenario, norm, alpha)
        out["scenarios"][scenario] = {
            "val": {metric: mean_metric(val[key], metric) for metric in SERVICE_METRICS},
            "test": {metric: mean_metric(test[key], metric) for metric in SERVICE_METRICS},
            "vs_pref_only": paired(test, scenario, norm, alpha, test_masks["all"], seed),
            "vs_selected": paired_keys(test, key, final_key(scenario, *selected), test_masks["all"], seed),
            "gamma_vs_pref_only": {segment: paired(test, scenario, norm, alpha, test_masks[segment], seed) for segment in gamma_segments},
        }
    return out


# --- figures --------------------------------------------------------------------------------


def _style_axis(ax: Any) -> None:
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def plot_figures(report: dict[str, Any], val: Mapping[Key, Result], test: Mapping[Key, Result], test_masks: Mapping[str, np.ndarray], figures_dir: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figures_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "font.size": 9})
    norm_star = report["selection"]["norm"]
    alpha_star = report["selection"]["alpha"]
    service_norm, service_alpha = report["service_default"]["norm"], report["service_default"]["alpha"]
    norms = hybrid.PREFERENCE_NORMS

    # 1. NDCG@10 vs alpha, val and test, both norms; bottom row zooms on alpha in [0.9, 1].
    curves = {"val": curve(val, SELECTION_SCENARIO), "test": curve(test, SELECTION_SCENARIO)}
    fig, axes = plt.subplots(2, 2, figsize=(10, 7.4))
    for col, split in enumerate(("val", "test")):
        for row, (low, high) in enumerate(((0.0, 1.0), (0.9, 1.0))):
            ax = axes[row, col]
            for color, norm in zip(SERIES_COLORS, norms):
                xs = [a for a in alphas_for(norm) if low <= a <= high]
                ax.plot(xs, [curves[split][(norm, a)] for a in xs], color=color, linewidth=2, marker="o", markersize=4, label=f"norm = {norm}")
            ax.plot([alpha_star], [curves[split][(norm_star, alpha_star)]], linestyle="none", marker="*", markersize=14, color=INK, label=f"selected (norm={norm_star}, alpha={alpha_star:g})")
            if low <= service_alpha <= high:
                ax.plot([service_alpha], [curves[split][(service_norm, service_alpha)]], linestyle="none", marker="D", markersize=8, markerfacecolor="white", markeredgecolor=INK, markeredgewidth=1.5, label=f"service default (norm={service_norm}, alpha={service_alpha:g})")
            ax.set_xlim(low - (high - low) * 0.02, high + (high - low) * 0.02)
            ax.set_title(f"{split} NDCG@{TOP_K}, {SCENARIO_NAMES[SELECTION_SCENARIO]}" + (" (zoom)" if row else ""), color=INK)
            ax.set_xlabel("alpha (beta = 1 - alpha)")
            _style_axis(ax)
        axes[0, col].legend(loc="lower right", fontsize=7, frameon=False)
    axes[0, 0].set_ylabel(f"mean NDCG@{TOP_K} (sampled val groups)")
    axes[0, 1].set_ylabel(f"mean NDCG@{TOP_K} (full-ranking test)")
    fig.suptitle("FinalScore = alpha * PreferenceScore + beta * FaceFit - simulated data (selection on val only)", color=INK)
    fig.tight_layout()
    fig.savefig(figures_dir / "ndcg_vs_alpha.png", dpi=150)
    plt.close(fig)

    # 2. Test NDCG@10 vs alpha per gamma segment.
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.0))
    for ax, segment in zip(axes, ("gamma_low", "gamma_mid", "gamma_high")):
        seg_curve = curve(test, SELECTION_SCENARIO, test_masks[segment])
        for color, norm in zip(SERIES_COLORS, norms):
            xs = alphas_for(norm)
            ax.plot(xs, [seg_curve[(norm, a)] for a in xs], color=color, linewidth=2, marker="o", markersize=3, label=f"norm = {norm}")
        ax.axvline(alpha_star, color=MUTED, linewidth=1, linestyle=":", label=f"selected alpha = {alpha_star:g}")
        n_users = int(test_masks[segment].sum())
        ax.set_title(f"{segment} (n = {n_users})", color=INK)
        ax.set_xlabel("alpha (beta = 1 - alpha)")
        _style_axis(ax)
    axes[0].set_ylabel(f"test NDCG@{TOP_K}")
    axes[0].legend(loc="lower right", fontsize=7, frameon=False)
    fig.suptitle(f"Test NDCG@{TOP_K} by face-shape interest gamma ({SCENARIO_NAMES[SELECTION_SCENARIO]}; y-axes differ)", color=INK)
    fig.tight_layout()
    fig.savefig(figures_dir / "ndcg_vs_alpha_by_gamma.png", dpi=150)
    plt.close(fig)

    # 3 + 4. Test NDCG@10 / mean FaceFit@10 vs alpha per face scenario, one panel per norm.
    for name, metric, ylabel in (
        ("true_vs_noisy.png", SELECTION_METRIC, f"test NDCG@{TOP_K}"),
        ("facefit_at_k.png", f"mean_facefit@{TOP_K}", f"mean FaceFit of the top {TOP_K} (true shape)"),
    ):
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
        for ax, norm in zip(axes, norms):
            xs = alphas_for(norm)
            for color, scenario in zip(SERIES_COLORS, SCENARIOS):
                ys = [mean_metric(test[final_key(scenario, norm, a)], metric) for a in xs]
                ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=3, label=SCENARIO_NAMES[scenario])
            if norm == norm_star:
                ax.axvline(alpha_star, color=MUTED, linewidth=1, linestyle=":", label=f"selected alpha = {alpha_star:g}")
            ax.set_title(f"preference norm = {norm}", color=INK)
            ax.set_xlabel("alpha (beta = 1 - alpha)")
            _style_axis(ax)
            ax.legend(loc="best", fontsize=7, frameon=False)
        axes[0].set_ylabel(ylabel)
        fig.suptitle(f"{ylabel} vs alpha - true vs noisy face shape (AI 1 test predictions)", color=INK)
        fig.tight_layout()
        fig.savefig(figures_dir / name, dpi=150)
        plt.close(fig)


# --- SUMMARY.md -----------------------------------------------------------------------------


def _ci(cell: Mapping[str, Any], digits: int = 4) -> str:
    if cell["ci_low"] is None:
        return f"{cell['mean']:.{digits}f}"
    return f"{cell['mean']:.{digits}f} [{cell['ci_low']:.{digits}f}, {cell['ci_high']:.{digits}f}]"


def _delta(sig: Mapping[str, Any]) -> str:
    return f"{sig['delta']:+.4f} [{sig['ci_low']:+.4f}, {sig['ci_high']:+.4f}]"


def _p(value: float) -> str:
    return "< 0.001" if value < 0.001 else f"{value:.3f}"


def _significant(sig: Mapping[str, Any]) -> bool:
    return sig["ci_low"] > 0 or sig["ci_high"] < 0


def _delta_text(sig: Mapping[str, Any]) -> str:
    """Wording of a paired difference, driven by its sign and CI."""
    ci = f"95% CI [{sig['ci_low']:+.4f}, {sig['ci_high']:+.4f}]"
    if _significant(sig):
        direction = "increases" if sig["delta"] > 0 else "decreases"
        return f"{direction} by {abs(sig['delta']):.4f} ({ci}, p = {_p(sig['p_value'])}, significant)"
    return f"changes by {sig['delta']:+.4f} ({ci} contains 0, p = {_p(sig['p_value'])}, not statistically significant)"


def findings_section(report: dict[str, Any]) -> list[str]:
    sel = report["selection"]
    comp = report["comparison"]
    sig = report["significance"]
    seg = report["gamma_segments"]
    paragraphs: list[str] = []

    if sel["fallback"]:
        first = (
            f"On validation (noisy face shape, soft probabilities), the best configuration uses PreferenceScore only "
            f"(α* = 1, val NDCG@10 = {sel['val_ndcg@10']:.4f}): adding FaceFit does not help on validation, so the service keeps α = 1, β = 0. "
            f"To still measure the effect of FaceFit, the test compares the best configuration with α < 1 (norm = {comp['norm']}, α = {comp['alpha']:g}, "
            f"val NDCG@10 = {comp['val_ndcg@10']:.4f}) with Preference only."
        )
    else:
        first = (
            f"On validation (noisy face shape, soft probabilities), the best configuration is norm = {sel['norm']}, α* = {sel['alpha']:g}, "
            f"β* = {sel['beta']:g} (val NDCG@10 = {sel['val_ndcg@10']:.4f}, against {report['val_pref_only']:.4f} with Preference only)."
        )
    paragraphs.append(first)

    changes = [f"with the {SCENARIO_TEXT[scenario]} it {_delta_text(sig[scenario])}" for scenario in SCENARIOS]
    paragraphs.append("On the test set (full ranking), NDCG@10 of the compared configuration against Preference only: " + "; ".join(changes) + ".")

    best = report["val_best_per_norm"]
    paragraphs.append(
        f"The two Preference scales on validation: the raw score reaches at best {best['none']['val_ndcg@10']:.4f} "
        f"(α = {best['none']['alpha']:g}), the rank-normalized score at best {best['rank']['val_ndcg@10']:.4f} (α = {best['rank']['alpha']:g}); "
        f"the selected scale is `{sel['norm']}`."
    )

    d_true, d_soft, d_hard = (sig[s]["delta"] for s in SCENARIOS)
    any_significant = any(_significant(sig[s]) for s in SCENARIOS)
    noise = (
        f"By face-shape scenario, the NDCG@10 difference is {d_true:+.4f} (true face shape), {d_soft:+.4f} (noisy, soft probabilities) "
        f"and {d_hard:+.4f} (noisy, hard label)"
    )
    if not any_significant:
        noise += (
            "; all three confidence intervals contain 0, so over all users we cannot conclude that the gain shrinks with noise, "
            "or that soft probabilities are better than hard labels."
        )
    else:
        noise += "; " + ("the gain shrinks when the face shape is predicted wrong" if d_soft < d_true else "the gain does not shrink when the face shape is predicted wrong")
        noise += ", and soft probabilities " + ("keep more of the gain than hard labels." if d_soft > d_hard else "are not better than hard labels.")
    paragraphs.append(noise)

    for scenario in (SELECTION_SCENARIO, "true"):
        parts = [f"{GAMMA_TEXT[segment]} (n = {seg[scenario][segment]['n_users']}) {_delta_text(seg[scenario][segment])}" for segment in GAMMA_TEXT]
        text = f"By γ group (test, {SCENARIO_TEXT[scenario]}), NDCG@10: " + "; ".join(parts) + ". "
        significant = [GAMMA_TEXT[segment] for segment in GAMMA_TEXT if _significant(seg[scenario][segment])]
        deltas = {segment: seg[scenario][segment]["delta"] for segment in GAMMA_TEXT}
        largest = max(deltas, key=deltas.get)
        if significant:
            text += f"Groups with a significant change: {', '.join(significant)}. "
        else:
            text += "No group has a statistically significant change. "
        text += f"The largest difference is in the {GAMMA_TEXT[largest]} group ({deltas[largest]:+.4f})"
        text += (
            ", in line with the hypothesis that FaceFit helps users who care a lot about face shape."
            if largest == "gamma_high" and deltas["gamma_high"] > 0
            else ", which does not match the hypothesis that FaceFit mainly helps the high γ group."
        )
        paragraphs.append(text)

    face_significant = [
        f"{segment.removeprefix('face_')} ({seg[SELECTION_SCENARIO][segment]['delta']:+.4f}, p = {_p(seg[SELECTION_SCENARIO][segment]['p_value'])})"
        for segment in report["segment_order"]
        if segment.startswith("face_") and _significant(seg[SELECTION_SCENARIO][segment])
    ]
    paragraphs.append(
        "By true face shape (test, soft probabilities), groups with a significant change: " + ", ".join(face_significant) + "."
        if face_significant
        else "By true face shape (test, soft probabilities), no group has a statistically significant change."
    )

    before = report["service_before"]
    scale = (
        f"With the raw Preference scale (median PreferenceScore on test = {before['test_pref_median']:.4f}), the old service default "
        f"(α = {before['alpha']:g}, β = {round(1 - before['alpha'], 3):g}) gives a test NDCG@10 of "
        f"{before['test_ndcg@10']:.4f}, against {before['test_pref_only']:.4f} for Preference only and {before['test_facefit_only']:.4f} for FaceFit only"
    )
    gap_pref = abs(before["test_ndcg@10"] - before["test_pref_only"])
    gap_fit = abs(before["test_ndcg@10"] - before["test_facefit_only"])
    scale += (
        ": the result is closer to FaceFit only, so FaceFit dominates Preference on this scale."
        if gap_fit < gap_pref
        else ": the result is closer to Preference only than to FaceFit only."
    )
    paragraphs.append(scale)

    fit = report["facefit_top10"]
    paragraphs.append(
        f"The mean FaceFit of the top 10 (true face shape, test, soft probabilities) goes {'up' if fit['config'] >= fit['pref_only'] else 'down'} "
        f"from {fit['pref_only']:.3f} (Preference only) to {fit['config']:.3f} with the compared configuration; "
        f"frame-shape diversity@10 goes from {fit['div_pref_only']:.3f} to {fit['div_config']:.3f}."
    )

    test_best = report["test_curve_best"]
    if test_best["norm"] == sel["norm"] and test_best["alpha"] == sel["alpha"]:
        paragraphs.append("The best point of the test α curve is the configuration selected on validation.")
    else:
        paragraphs.append(
            f"Note: on test, the highest point of the α curve is norm = {test_best['norm']}, α = {test_best['alpha']:g} "
            f"(NDCG@10 = {test_best['ndcg@10']:.4f}), not the configuration selected on validation; the configuration is not re-selected on test."
        )
    return paragraphs


def service_default_section(report: dict[str, Any]) -> list[str]:
    """Section on the product-chosen service default, wording driven by the numbers."""
    sel = report["selection"]
    svc = report["service_default"]
    before = report["service_before"]
    lines = [
        f"The experiment selects on validation: norm = `{sel['norm']}`, α = {sel['alpha']:g}, β = {sel['beta']:g}. "
        f"The service uses **`PREFERENCE_NORM={svc['norm']}`, `RANK_ALPHA={svc['alpha']:g}`, `RANK_BETA={svc['beta']:g}`** as a **product choice**, "
        "not the configuration the experiment selects. Reason: with a very small β, the face shape has almost no effect for guests "
        "(their PreferenceScore is the rank-normalized popularity), while this experiment only measures users with a history. "
        "The table below is the measured cost (or gain) of that choice for users with a history.",
        "",
        "| scenario | val NDCG@10 | test NDCG@10 | test HR@10 | test mean FaceFit@10 | Δ vs pref_only [95% CI], p | Δ vs selected [95% CI], p |",
        "|---|---|---|---|---|---|---|",
    ]
    for scenario in SCENARIOS:
        cell = svc["scenarios"][scenario]
        lines.append(
            f"| {scenario} | {cell['val'][SELECTION_METRIC]:.4f} | {cell['test'][SELECTION_METRIC]:.4f} | {cell['test'][f'hitrate@{TOP_K}']:.4f} | "
            f"{cell['test'][f'mean_facefit@{TOP_K}']:.4f} | {_delta(cell['vs_pref_only'])}, {_p(cell['vs_pref_only']['p_value'])} | "
            f"{_delta(cell['vs_selected'])}, {_p(cell['vs_selected']['p_value'])} |"
        )
    lines += ["", "| γ segment | scenario | n | Δ vs pref_only [95% CI] | p |", "|---|---|---|---|---|"]
    for segment in GAMMA_TEXT:
        for scenario in SCENARIOS:
            cell = svc["scenarios"][scenario]["gamma_vs_pref_only"][segment]
            lines.append(f"| {segment} | {scenario} | {cell['n_users']} | {_delta(cell)} | {_p(cell['p_value'])} |")

    main = svc["scenarios"][SELECTION_SCENARIO]
    vs_pref, vs_sel = main["vs_pref_only"], main["vs_selected"]
    text = (
        f"With the noisy face shape (soft probabilities, the closest to real use), the service default reaches a test NDCG@10 of {main['test'][SELECTION_METRIC]:.4f}: "
        f"against Preference only it {_delta_text(vs_pref)}; against the configuration the experiment selects it {_delta_text(vs_sel)}."
    )
    worse = [SCENARIO_TEXT[s] for s in SCENARIOS if _significant(svc["scenarios"][s]["vs_pref_only"]) and svc["scenarios"][s]["vs_pref_only"]["delta"] < 0]
    better = [SCENARIO_TEXT[s] for s in SCENARIOS if _significant(svc["scenarios"][s]["vs_pref_only"]) and svc["scenarios"][s]["vs_pref_only"]["delta"] > 0]
    if worse:
        text += f" The service default is **significantly worse than Preference only** with the {', '.join(worse)}: this is the accuracy cost of the product choice."
    if better:
        text += f" The service default is significantly better than Preference only with the {', '.join(better)}."
    if not worse and not better:
        text += " In all three scenarios, the difference from Preference only is not statistically significant."
    gamma = main["gamma_vs_pref_only"]
    text += (
        " By γ group (soft probabilities): "
        + "; ".join(f"{label} {gamma[segment]['delta']:+.4f} (p = {_p(gamma[segment]['p_value'])})" for segment, label in GAMMA_TEXT.items())
        + "."
    )
    fit_gain = main["test"][f"mean_facefit@{TOP_K}"] - report["facefit_top10"]["pref_only"]
    text += f" In return, the mean FaceFit of the top 10 (true face shape) {'rises' if fit_gain >= 0 else 'falls'} by {abs(fit_gain):.3f} against Preference only."
    text += (
        f" Against the old default (`none`, α = {before['alpha']:g}), test NDCG@10 changes by {main['test'][SELECTION_METRIC] - before['test_ndcg@10']:+.4f} "
        f"({before['test_ndcg@10']:.4f} → {main['test'][SELECTION_METRIC]:.4f})."
    )
    return lines + ["", text]


SCENARIO_TEXT = {
    "true": "true face shape",
    "noisy_soft": "noisy face shape (soft probabilities)",
    "noisy_hard": "noisy face shape (hard label)",
}
GAMMA_TEXT = {"gamma_low": "low γ", "gamma_mid": "mid γ", "gamma_high": "high γ"}

LIMITATIONS = [
    "The data is simulated: the simulator's behavior function has the term `γ_u·M` (the same compatibility table FaceFit uses), "
    "so part of the FaceFit gain reflects the simulator's assumption and is not evidence from real users.",
    "There is no result table on real data: `data/real` has no personas and the local `face_analyses` table was empty, so FaceFit could not be computed.",
    "The noisy scenarios draw from the 701 test images of the AI-1 model; DIAMOND has only 19 images to draw from, so the noise of that group is less varied.",
    "The offline ranking has no diversity re-rank and breaks ties by `product_id` (the service breaks ties by popularity); "
    "the rows with α = 0 or a small α have many equal scores, so they depend on this order.",
    "The configuration is selected on sampled val groups (21 rows per group), while test ranks 25–58 candidates; the preference model was also "
    "tuned and calibrated on these val groups, so the α selected on val can differ from the best α on test.",
    "The result still has to be checked on real traffic (A/B test).",
]


def write_summary(report: dict[str, Any], test_cells: Mapping[tuple[str, ...], dict[str, Any]], val_curve: Mapping[tuple[str, float], float], test_curve: Mapping[tuple[str, float], float], path: Path) -> None:
    sel = report["selection"]
    comp = report["comparison"]
    svc = report["service_default"]
    lines = [
        "# Hybrid experiment - PreferenceScore vs PreferenceScore + FaceFit",
        "",
        f"Generated by `python -m recsys.experiments.experiment_hybrid` (seed {report['settings']['seed']}). **All numbers are on simulated data.** "
        "Do not edit by hand - rerun `make experiment-hybrid`.",
        "",
        "## Protocol",
        "",
        f"- Model: `{report['settings']['model_dir']}` (frozen; nothing is trained here). Dataset `{report['settings']['dataset_dir']}`, "
        f"{report['settings']['n_catalog_products']} catalog products.",
        "- `FinalScore = alpha * pref + beta * FaceFit`, `beta = 1 - alpha`, computed by `app.ml.hybrid.final_score`; FaceFit by "
        "`app.ml.face_fit.face_fit` (service code, imported). `pref` = calibrated PreferenceScore, either raw (`norm = none`, the "
        "old service default) or rank-normalized inside each candidate list (`norm = rank`, top = 1).",
        f"- alpha grid 0.0, 0.1, ..., 1.0 for both norms; norm `none` also 0.90, 0.91, ..., 1.00, 0.995, 0.999. alpha = 1 = `pref_only`, "
        f"alpha = 0 = `facefit_only`. `facefit_filter` = `pref + {FILTER_BONUS:g} * [FaceFit >= {FIT_FILTER_MIN}]`. `popularity` = reference.",
        f"- Face scenarios: `true` = one-hot of the persona's face shape; `noisy_soft` / `noisy_hard` = probabilities / argmax one-hot of a "
        f"real AI-1 (SVM) test image with the same true shape (`{report['settings']['face_probabilities']}`), {N_NOISE_DRAWS} seeded draws "
        "per user, the same draws for every configuration and split; a user's metric = mean over draws.",
        f"- Metrics as in `preference_results.md` (ties by `product_id`), 95% CI = {N_BOOTSTRAP} user-bootstrap resamples. `mean_facefit@{TOP_K}` uses the TRUE "
        f"shape; `diversity@{TOP_K}` = 1 - sum of squared frame-shape shares in the top {TOP_K}; `coverage@{TOP_K}` = catalog share (no CI).",
        f"- Segments: gamma low (< {GAMMA_LOW}), mid, high (> {GAMMA_HIGH}); true face shape. Persona fields are used only for segments and the noise draws.",
        "- **Selection on val only**: argmax of the mean val-group NDCG@10 (sampled 1 + 20 groups, optimistic), all users, `noisy_soft`; "
        "ties -> larger alpha, then `none`. Test (`eval_candidates`, full ranking) is reported once and never used to choose.",
        "",
        "## Selected configuration",
        "",
        f"- **norm\\* = `{sel['norm']}`, alpha\\* = {sel['alpha']:g}, beta\\* = {sel['beta']:g}** (val NDCG@10 = {sel['val_ndcg@10']:.4f}; "
        f"`pref_only` = {report['val_pref_only']:.4f}).",
    ]
    if sel["fallback"]:
        lines.append(
            f"- alpha\\* = 1: **no FaceFit gain on validation**. The paired test below compares the best alpha < 1 instead "
            f"(norm `{comp['norm']}`, alpha {comp['alpha']:g}, val NDCG@10 = {comp['val_ndcg@10']:.4f}); the service keeps the selected values."
        )
    lines += [
        "",
        f"## NDCG@{TOP_K} vs alpha ({SCENARIO_NAMES[SELECTION_SCENARIO]}, all users)",
        "",
        "Val = sampled groups (selection); test = full ranking (report only). `*` = selected.",
        "",
        "| alpha | val none | test none | val rank | test rank |",
        "|---|---|---|---|---|",
    ]
    for alpha in alphas_for("none"):
        cells = []
        for norm in hybrid.PREFERENCE_NORMS:
            for source in (val_curve, test_curve):
                value = source.get((norm, alpha))
                mark = "*" if (norm, alpha) == (sel["norm"], sel["alpha"]) else ""
                cells.append("-" if value is None else f"{value:.4f}{mark}")
        lines.append(f"| {alpha:g} | " + " | ".join(cells) + " |")

    columns = ["ndcg@5", "ndcg@10", "hitrate@5", "hitrate@10", "precision@10", f"mean_facefit@{TOP_K}", f"diversity@{TOP_K}", COVERAGE]
    lines += ["", "## Test - all users (full ranking)", "", "| scenario | configuration | n | " + " | ".join(columns) + " |", "|---|---|---|" + "---|" * len(columns)]
    for scenario in SCENARIOS:
        rows_spec = [
            ("pref_only", (scenario, "none", "pref_only", alpha_text(1.0))),
            ("facefit_only", (scenario, "none", "facefit_only", alpha_text(0.0))),
            ("facefit_filter", (scenario, "none", "facefit_filter", "")),
            ("before: none, alpha 0.6", (scenario, "none", "final", alpha_text(0.6))),
            (f"service default: {svc['norm']}, alpha {svc['alpha']:g}", (scenario, svc["norm"], config_name(svc["alpha"]), alpha_text(svc["alpha"]))),
            (f"selected: {sel['norm']}, alpha {sel['alpha']:g}", (scenario, sel["norm"], config_name(sel["alpha"]), alpha_text(sel["alpha"]))),
        ]
        if sel["fallback"]:
            rows_spec.append((f"compared: {comp['norm']}, alpha {comp['alpha']:g}", (scenario, comp["norm"], config_name(comp["alpha"]), alpha_text(comp["alpha"]))))
        for label, key in rows_spec:
            cells = [_ci(test_cells[(*key, "all", column)]) for column in columns]
            lines.append(f"| {scenario} | {label} | {test_cells[(*key, 'all', 'ndcg@10')]['n_users']} | " + " | ".join(cells) + " |")
    pop = ("-", "-", "popularity", "")
    lines.append(f"| - | popularity | {test_cells[(*pop, 'all', 'ndcg@10')]['n_users']} | " + " | ".join(_ci(test_cells[(*pop, "all", c)]) for c in columns) + " |")

    lines += [
        "",
        f"## Significance (test, paired bootstrap of per-user NDCG@{TOP_K})",
        "",
        f"Compared: `{report['significance']['true']['compared']}`. Two-sided p = 2 * min(P(delta* <= 0), P(delta* >= 0)).",
        "",
        "| scenario | pref_only | compared | delta [95% CI] | p | n |",
        "|---|---|---|---|---|---|",
    ]
    for scenario in SCENARIOS:
        sig = report["significance"][scenario]
        lines.append(f"| {scenario} | {sig['pref_only']:.4f} | {sig['config']:.4f} | {_delta(sig)} | {_p(sig['p_value'])} | {sig['n_users']} |")

    lines += [
        "",
        f"## Segments (test, NDCG@{TOP_K}, compared configuration - pref_only)",
        "",
        "| segment | scenario | n | pref_only | compared | delta [95% CI] | p |",
        "|---|---|---|---|---|---|---|",
    ]
    for segment in report["segment_order"]:
        for scenario in SCENARIOS:
            cell = report["gamma_segments"][scenario][segment]
            lines.append(
                f"| {segment} | {scenario} | {cell['n_users']} | {cell['pref_only']:.4f} | {cell['config']:.4f} | {_delta(cell)} | {_p(cell['p_value'])} |"
            )

    lines += ["", "## Service default", ""] + service_default_section(report)
    lines += ["", "## Findings (generated from the numbers)", ""]
    for paragraph in findings_section(report):
        lines += [paragraph, ""]
    lines += ["## Limitations", ""] + [f"- {item}" for item in LIMITATIONS]
    lines += [
        "",
        "## Files",
        "",
        "- `results_val.csv`, `results_test.csv` - every configuration x norm x scenario x segment x metric (long format)",
        "- `results.json` - selection, significance, segment comparison, run settings",
        f"- `figures/ndcg_vs_alpha.png` - val and test NDCG@{TOP_K} vs alpha, both norms, selected point (bottom row: alpha 0.9-1)",
        f"- `figures/ndcg_vs_alpha_by_gamma.png` - test NDCG@{TOP_K} vs alpha per gamma segment",
        f"- `figures/true_vs_noisy.png` - test NDCG@{TOP_K} vs alpha for the true / noisy-soft / noisy-hard face shape",
        f"- `figures/facefit_at_k.png` - mean FaceFit of the top {TOP_K} vs alpha",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


# --- main -----------------------------------------------------------------------------------


def load_model(model_dir: Path) -> tuple[Any, dict[str, Any]]:
    import xgboost

    card = read_json(model_dir / MODEL_CARD)
    if card is None or not (model_dir / MODEL_FILE).is_file():
        fail(f"{model_dir} must hold {MODEL_FILE} + {MODEL_CARD} (an exported XGBoost model)")
    if card.get("feature_names") != features.feature_names():
        fail(f"{model_dir / MODEL_CARD}: feature_names differ from app.ml.features.feature_names()")
    return xgboost.Booster(model_file=str(model_dir / MODEL_FILE)), card


def main() -> None:
    args = build_parser().parse_args()
    started = time.monotonic()
    booster, card = load_model(args.model_dir)
    meta = read_json(args.dataset_dir / DATASET_META_JSON) or {}
    n_catalog = int(meta["n_catalog_products"])
    if not args.personas.is_file():
        fail(f"{args.personas} not found - run `make all CATALOG_SOURCE=seed` first")
    personas = pd.read_parquet(args.personas).set_index("user_id")
    if args.service_alpha not in alphas_for(args.service_norm):
        fail(f"--service-alpha {args.service_alpha} is not on the alpha grid of norm {args.service_norm}: {alphas_for(args.service_norm)}")
    try:
        probs = face_noise.load_face_probabilities(args.face_probabilities)
    except (FileNotFoundError, ValueError) as exc:
        fail(str(exc))

    splits = {name: load_scored_split(args.dataset_dir, name, booster, card["calibration"]) for name in ("val", "eval_candidates")}
    all_users = sorted(set(splits["val"].users) | set(splits["eval_candidates"].users))
    missing = sorted(set(all_users) - set(personas.index))
    if missing:
        fail(f"{len(missing)} dataset users are missing from {args.personas}")
    draws = face_noise.draw_images(personas.loc[all_users, "face_shape"].astype(str).to_dict(), probs.labels, N_NOISE_DRAWS, args.seed)
    shape_index = {shape.value: i for i, shape in enumerate(face_noise.FACE_SHAPES)}

    results: dict[str, dict[Key, Result]] = {}
    masks: dict[str, dict[str, np.ndarray]] = {}
    for name, split in splits.items():
        true_idx = personas.loc[split.users, "face_shape"].astype(str).map(shape_index).to_numpy()
        split.fit = scenario_fits(split, true_idx, draws, probs)
        masks[name] = segment_masks(split.users, personas)
        results[name] = run_split(split, n_catalog, masks[name])
    val, test = results["val"], results["eval_candidates"]
    test_masks = masks["eval_candidates"]

    # Selection on val only, then the paired comparison on test.
    val_curve = curve(val, SELECTION_SCENARIO)
    test_curve = curve(test, SELECTION_SCENARIO)
    norm_star, alpha_star = select_config(val_curve)
    fallback = alpha_star == 1.0
    norm_cmp, alpha_cmp = select_config(val_curve, exclude_pref_only=True) if fallback else (norm_star, alpha_star)
    segment_order = ["all", "gamma_low", "gamma_mid", "gamma_high"] + [f"face_{shape.value}" for shape in face_noise.FACE_SHAPES]
    significance = {scenario: paired(test, scenario, norm_cmp, alpha_cmp, test_masks["all"], args.seed) for scenario in SCENARIOS}
    segments = {
        scenario: {segment: paired(test, scenario, norm_cmp, alpha_cmp, test_masks[segment], args.seed) for segment in segment_order}
        for scenario in SCENARIOS
    }
    test_best_norm, test_best_alpha = select_config(test_curve)
    service = (args.service_norm, args.service_alpha)
    service_default = service_default_block(val, test, test_masks, service, (norm_star, alpha_star), args.seed)
    cmp_result = test[final_key(SELECTION_SCENARIO, norm_cmp, alpha_cmp)]
    pref_result = test[final_key(SELECTION_SCENARIO, norm_cmp, 1.0)]
    report: dict[str, Any] = {
        "settings": {
            "seed": args.seed,
            "n_noise_draws": N_NOISE_DRAWS,
            "n_bootstrap": N_BOOTSTRAP,
            "top_k": TOP_K,
            "dataset_dir": str(args.dataset_dir),
            "personas": str(args.personas),
            "model_dir": str(args.model_dir),
            "model_created_at": card.get("created_at"),
            "face_probabilities": str(args.face_probabilities),
            "n_face_images": int(len(probs.labels)),
            "n_catalog_products": n_catalog,
            "n_users": {"val": int(splits["val"].n_groups), "test": int(splits["eval_candidates"].n_groups)},
            "alphas": {norm: alphas_for(norm) for norm in hybrid.PREFERENCE_NORMS},
            "gamma_bounds": [GAMMA_LOW, GAMMA_HIGH],
        },
        "selection": {
            "scenario": SELECTION_SCENARIO,
            "metric": f"val mean group {SELECTION_METRIC}",
            "tie_rule": "larger alpha, then norm none",
            "norm": norm_star,
            "alpha": alpha_star,
            "beta": round(1.0 - alpha_star, 3),
            "val_ndcg@10": val_curve[(norm_star, alpha_star)],
            "fallback": fallback,
        },
        "comparison": {"norm": norm_cmp, "alpha": alpha_cmp, "val_ndcg@10": val_curve[(norm_cmp, alpha_cmp)], "is_selected": not fallback},
        "val_pref_only": val_curve[(norm_star, 1.0)],
        "val_curve": {norm: {alpha_text(a): val_curve[(norm, a)] for a in alphas_for(norm)} for norm in hybrid.PREFERENCE_NORMS},
        "test_curve": {norm: {alpha_text(a): test_curve[(norm, a)] for a in alphas_for(norm)} for norm in hybrid.PREFERENCE_NORMS},
        "test_curve_best": {"norm": test_best_norm, "alpha": test_best_alpha, "ndcg@10": test_curve[(test_best_norm, test_best_alpha)]},
        "significance": significance,
        "segment_order": segment_order,
        "gamma_segments": segments,
        "service_before": {
            "norm": SERVICE_BEFORE[0],
            "alpha": SERVICE_BEFORE[1],
            "test_ndcg@10": test_curve[SERVICE_BEFORE],
            "test_pref_only": test_curve[(SERVICE_BEFORE[0], 1.0)],
            "test_facefit_only": test_curve[(SERVICE_BEFORE[0], 0.0)],
            "test_pref_median": float(np.median(splits["eval_candidates"].pref["none"])),
        },
        "val_best_per_norm": {
            norm: {"alpha": alpha, "val_ndcg@10": val_curve[(norm, alpha)]}
            for norm, alpha in (select_config({k: v for k, v in val_curve.items() if k[0] == n}) for n in hybrid.PREFERENCE_NORMS)
        },
        "service_default": service_default,
        "facefit_top10": {
            "pref_only": mean_metric(pref_result, f"mean_facefit@{TOP_K}"),
            "config": mean_metric(cmp_result, f"mean_facefit@{TOP_K}"),
            "div_pref_only": mean_metric(pref_result, f"diversity@{TOP_K}"),
            "div_config": mean_metric(cmp_result, f"diversity@{TOP_K}"),
        },
    }

    args.reports_dir.mkdir(parents=True, exist_ok=True)
    val_rows = table_rows(val, masks["val"], args.seed)
    test_rows = table_rows(test, test_masks, args.seed)
    write_rows(val_rows, args.reports_dir / "results_val.csv")
    write_rows(test_rows, args.reports_dir / "results_test.csv")
    write_json(report, args.reports_dir / "results.json")
    write_summary(report, cells_of(test_rows), val_curve, test_curve, args.reports_dir / "SUMMARY.md")
    plot_figures(report, val, test, test_masks, args.reports_dir / "figures")
    print(
        f"selected norm={norm_star} alpha={alpha_star:g} beta={round(1.0 - alpha_star, 3):g} "
        f"(val NDCG@10 {val_curve[(norm_star, alpha_star)]:.4f}); wrote {args.reports_dir} in {time.monotonic() - started:.1f}s"
    )


if __name__ == "__main__":
    main()
