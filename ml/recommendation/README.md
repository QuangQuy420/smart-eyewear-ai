# ml/recommendation

Offline pipeline of AI 2 (recommendations from behavior / PreferenceScore): simulated user behavior ->
ranking dataset with 63 features -> baselines + XGBoost -> model exported for `recommendation-service`.
This is not a service.

This file lists the commands stage by stage. The overview of the whole `ml/` folder is in
[`../README.md`](../README.md) (section `recommendation/`).

Run every command inside `ml/recommendation/`. The Makefile uses `.venv/bin/python` when it exists, so
you do not need to activate the venv. If there is no venv yet:

```bash
uv venv -p 3.11 .venv
uv pip install -p .venv/bin/python -r requirements.txt
```

**With the default folders, the commands overwrite the real files**: `data/sim/`, `data/models/`,
`reports/` (in git) and `recommendation-service/models/preference/` (read by the running service). The
commands below write everything to the scratch folder `data/demo/` (outside git) and leave the real files
alone.

## 1. Prepare the data

| # | Stage | Command | Module |
|---|---|---|---|
| 1 | Simulate 2,000 users over 90 days | `make simulate CATALOG_SOURCE=seed SIM_DIR=data/demo CARD_DIR=data/demo/reports` | `s1_sources.simulate` |
| 2 | Build the dataset (negative samples, 63 features, leave-last-out split) and the dataset card | `make dataset CATALOG_SOURCE=seed SIM_DIR=data/demo CARD_DIR=data/demo/reports` | `s2_dataset.build_dataset` |
| 1-2 | Both steps above | `make all CATALOG_SOURCE=seed SIM_DIR=data/demo CARD_DIR=data/demo/reports` | |

`CATALOG_SOURCE=seed` reads the 60-product catalog from `infra/seed/products.json`, so the system does not
have to run. Both steps take **50 seconds** on the dev machine (2026-12-18).

## 2. Train -> evaluate -> export

`make evaluate` and `make export` have no variable for the report folder / export folder, so stages 4 and
5 call Python directly. Run this line first:

```bash
export PYTHONPATH=../../recommendation-service:src
```

| # | Stage | Command | Module |
|---|---|---|---|
| 3 | Train the baselines and the models, pick the best model on val | `make train SIM_DIR=data/demo MODELS_DIR=data/demo/models` | `s3_training.train` |
| 4 | Evaluate on the test set (NDCG@10, HitRate@10) | `.venv/bin/python -m recsys.s4_evaluation.evaluate --dataset-dir data/demo/dataset --models-dir data/demo/models --reports-dir data/demo/reports` | `s4_evaluation.evaluate` |
| 5 | Package the best model | `.venv/bin/python -m recsys.s5_export.export --dataset-dir data/demo/dataset --models-dir data/demo/models --reports-dir data/demo/reports --run-name v0-demo-20261218 --export-dir data/demo/export` | `s5_export.export` |

Times on the dev machine (2026-12-18): training **3 min 30 s**, evaluation **42 s**, export a few seconds.
Stages 1-5 take about 5 minutes together. Lines to look for in the output:

```text
test: 36288 rows, 1728 groups                                  # dataset
best primary model: xgbrank (val NDCG@10 = 0.3816)             # train
popularity: test NDCG@10 = 0.2046                              # evaluate
xgbrank: test NDCG@10 = 0.2354                                 # evaluate
Exported XGBoost ranker as v0-demo-20261218-xgbrank (2.03 MB)  # export
```

Test results of that run (NDCG@10, all 1,728 users), the same as in `reports/preference_results.md`:

| Method | NDCG@10 |
|---|---|
| Popularity | 0.2046 |
| Content-based | 0.1472 |
| Logistic regression | 0.2124 |
| Random Forest | 0.2338 |
| XGBoost (classifier) | 0.2382 |
| XGBoost ranker (selected and exported) | 0.2354 |

## 3. Experiment: PreferenceScore + FaceFit

```bash
make experiment-hybrid SIM_DIR=data/demo HYBRID_DIR=data/demo/hybrid
```

Takes **6 minutes**. The experiment does not use the model of stage 5: it reads the exported model
`PREF_MODEL_DIR` (`v1-sim-20261110-xgbrank`) and the AI 1 test probabilities `FACE_PROBS`
(`../face-shape/reports/runs/v2-full-real-20261005/test_probabilities_svm.csv`). The last printed line:

```text
selected norm=none alpha=0.995 beta=0.005 (val NDCG@10 0.3829)
```

The results are identical to `reports/hybrid/SUMMARY.md`.

## Notes

- **A rerun gives the same results**, because the simulator and the training use fixed seeds. One
  exception: the logistic regression baseline differs in the 4th decimal (0.2124 against 0.2126 in the
  saved report).
- `make publish` and `make export-real` are not part of the training flow: they push data to / pull data
  from the running system (`docker compose` in `infra/`).
- The demo run scores the test set again. That is fine as long as no decision is made from those results.
- Delete the scratch run: `rm -rf data/demo`.
