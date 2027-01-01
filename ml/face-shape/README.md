# ml/face-shape

Offline pipeline of AI 1 (face-shape classification): raw photos -> 20 geometric features -> SVM / Random
Forest / XGBoost -> model exported for `face-processing-service`. This is not a service.

This file lists the commands stage by stage. The setup (system libraries, Python 3.11 venv, API key) and
the details of each step are in [`../README.md`](../README.md).

Run every command inside `ml/face-shape/`. The Makefile uses `.venv/bin/python` when it exists, so you do
not need to activate the venv.

## 1. Prepare the data

The results of these steps are kept in `data/datasets/full-real/` (outside git), so they do not have to run
again before training.

| # | Stage | Command | Module |
|---|---|---|---|
| 0 | Download the MediaPipe model | `make model` | - |
| 1 | Download the raw photos (needs network + an API key in `.env`) | `make download` | `s1_sources.download` |
| 2 | List the photos, remap the labels | `make manifest` | `s1_sources.manifest` |
| 3 | Build contact sheets for a visual check | `make review` | `s2_cleaning.contact_sheet` |
| 4 | Remove duplicate photos | `make dedup` | `s2_cleaning.dedup` |
| 5 | Group the photos by person | `make identity` | `s3_split.identity` |
| 6 | Extract the 478 landmarks | `make landmarks` | `s2_cleaning.extract_landmarks` |
| 7 | Compute the 20 geometric features | `make features` | `s4_features.build_features` |
| 8 | Split train / val / test by person | `make split` | `s3_split.split` |
| 9 | Write the dataset card | `make card` | `s3_split.dataset_card` |
| 0-9 | All steps above | `make all` | |

## 2. Train -> evaluate -> export

These commands need a run name (`RUN_NAME`). **Without the three scratch folders below, they write to the
real files**: `reports/runs/<RUN_NAME>/` (in git) and `face-processing-service/models/face_shape/` (read by
the running service).

Demo run into scratch folders (outside git), which leaves the real files alone:

```bash
ARGS="RUN_NAME=v0-demo-20261218 REPORTS=data/runs/demo-check/reports MODELS=data/runs/demo-check/models EXPORT_DIR=data/runs/demo-check/export"
```

| # | Stage | Command | Module |
|---|---|---|---|
| 10 | Tune (5-fold cross-validation, grouped by person), then refit and calibrate the probabilities | `make train $ARGS` | `s5_training.tune`, `s5_training.calibrate` |
| 10b | Calibrate again only, with the tuned parameters | `make calibrate $ARGS` | `s5_training.calibrate` |
| 11 | Evaluate once on the test set, with Rule v0 / Rule v1 | `make evaluate $ARGS` | `s6_evaluation.evaluate` |
| 11b | Leave out one feature group at a time (optional) | `make ablation $ARGS` | `s6_evaluation.ablation` |
| 12 | Package the best model (`model.joblib` + `model_card.json`) | `make export $ARGS` | `s7_export.export` |
| 10-12 | All in one command | `make train evaluate export $ARGS` | |

The single command takes **7 min 12 s** on the dev machine (2026-12-18); tuning is the longest part.
Lines to look for in the output:

```text
SVM (RBF): CV macro-F1 0.5157 with C=10, gamma=0.01        # train, part 1 (tuning)
calibrated CV macro-F1 0.4865                              # train, part 2 (calibration)
SVM (RBF): accuracy 0.5407, macro-F1 0.4851                # evaluate
Exported SVM (RBF) as v0-demo-20261218-svm (0.39 MB)       # export
```

Test results of that run, the same as the deployed run `v2-full-real-20261005` (the pipeline uses fixed
seeds, so a rerun gives the same results):

| Method | Accuracy | Macro-F1 |
|---|---|---|
| Rule v0 (the rule used before the models) | 0.1940 | 0.1113 |
| Rule v1 (nearest prototype, prototypes from the train set) | 0.4608 | 0.4085 |
| SVM (RBF) | 0.5407 | 0.4851 |
| Random Forest | 0.5093 | 0.4596 |
| XGBoost | 0.5164 | 0.4650 |

## 3. Experiment with synthetic images (runs v3, v4, v5)

```bash
make curated          # curated-synth -> curated-data -> curated-train -> curated-compare
make curated-compare  # only rebuilds the comparison tables from the saved metrics (metrics unchanged)
```

`make curated` retrains v3, v4 and v5 and **overwrites the reports in git** in `reports/runs/` and
`reports/comparisons/20261019-curated-vs-current/`. Do not use it for a demo.

## Notes

- **The quick test on the sample set from the top of the Makefile does not work.** `make train ...
  DATA=data/datasets/sample CV_FOLDS=2` stops in the calibration step with `every calibrated CV fold was
  skipped (calibration parts too small)`: the 100-image sample has too few DIAMOND photos. Use the full
  dataset.
- The demo run scores the test set again. That is fine as long as no decision is made from those results.
- Delete the scratch run: `rm -rf data/runs/demo-check`.
