# 🚑 A&E Admission Model: MLOps Lifecycle

The machinery that keeps a hospital prediction model safe after it goes live. At the end of triage in an emergency department, a model estimates how likely each patient is to be admitted, so the bed-management team can start finding beds earlier. This project replays a year of monthly operations for Wyvern Valley NHS Trust (invented) while the department changes around the model: every month it validates the new data against a contract, fingerprints it, trains and recalibrates candidates on a rolling window, puts them through a six-check promotion gate, stores them in an immutable registry with an audit log, serves the champion, shadow-scores its predecessor, monitors drift, and can roll back.

![Live performance by month](reports/live_performance.png)

## 🏛 Architecture

```mermaid
flowchart LR
    D[Monthly ED extract] --> V[Data contract<br/>+ quarantine]
    V --> F[Fingerprint]
    V --> T[Train on M-12..M-3<br/>pick + calibrate on M-2]
    T --> G{Promotion gate<br/>on hold-out M-1}
    G -- pass --> R[(Immutable registry<br/>aliases + audit log)]
    G -- fail --> R
    R -- champion --> S[Serve month M]
    R -- previous champion --> SH[Shadow scoring]
    S --> M[Drift + live metrics]
    SH --> RB{Auto-rollback guard}
    RB --> R
```

Design decisions, the alternatives I rejected and the limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, scikit-learn (logistic regression, gradient boosting, Platt scaling), pandas, NumPy, SciPy, Pydantic v2, matplotlib, pytest + Hypothesis

## 🧩 The problem

A model that was validated once is not safe forever. In one year this (synthetic) department goes through four changes, each of which can quietly break a model:

| Month | What happens | Kind of risk |
|---|---|---|
| Dec-Feb | Winter: more respiratory and frail elderly patients | Seasonal case mix |
| 2026-04 | An urgent treatment centre opens next door and takes 45% of minor walk-ins | Covariate shift |
| 2026-07 | An electronic record upgrade stops recording NEWS2 (the early-warning score) for 40% of ambulance arrivals | Data-quality incident |
| 2026-10 | A same-day emergency care unit starts discharging many chest-pain patients the same day | Concept drift |

The questions: **which model should be live each month, how do we know, and can we prove what was live and why?**

## ✨ Features

- **Data contract** with types, ranges, allowed values, duplicate removal, row quarantine and warn/error null-rate levels (`validation.py`).
- **Dataset fingerprints:** order-insensitive SHA-256 of the exact training rows, stored with every model.
- **Leakage-safe training:** strictly time-based windows; preprocessing fitted inside the pipeline on training rows only; model choice and Platt recalibration on a separate month.
- **Honest comparison:** every candidate is measured against a triage-rule baseline (admission rate by triage category and arrival mode).
- **Six-check promotion gate:** data quality, beats baseline by 0.02 AUROC, calibration (ECE ≤ 0.03), subgroup floor (age bands and deprivation quintiles ≥ 0.70 AUROC), non-inferiority to the champion (paired bootstrap), and an anti-churn "worth replacing" rule.
- **Immutable registry:** write-once read-only version folders, checksum verified on load, atomic alias updates, append-only audit log, stack-based rollback.
- **Monitoring:** PSI for every feature, prediction PSI, missing-rate jumps, live AUROC/ECE/capacity precision, shadow scoring of the previous champion, automatic rollback guard.
- **Validated scoring:** a Pydantic schema rejects out-of-range values and unknown fields before a patient is scored.
- **Structured JSON logs**, environment-variable configuration, `Makefile`, CLI.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
ae-mlops simulate                     # replay 2026 (about 40 s on a laptop), writes reports/
ae-mlops registry                     # every version, its data fingerprint and gate result
ae-mlops drift --month 2026-07        # drift of one month against the champion's reference data
ae-mlops score --json '{"attendance_id":"ED-DEMO-1","arrival_at":"2026-12-01T03:15:00","age":84,"sex":"F","arrival_mode":"ambulance","triage_category":2,"news2":6,"complaint_group":"frailty_falls","imd_decile":3,"prior_attendances_12m":2,"care_home":true}'
ae-mlops rollback --reason "drill"    # point the champion back at its predecessor
```

## 📟 Example output

All output below is copied from real runs (`ae-mlops simulate`, 38.7 s on an Apple M2).

### The year in one table

```
  month      candidate     gate       champion  live_auroc  live_ece drift_status                                 action
2026-01 v0001-000d849b promoted v0001-000d849b      0.9092    0.0085       stable                                     ok
2026-02 v0002-d4fdb4f1 rejected v0001-000d849b      0.9102    0.0079       stable                                     ok
2026-03 v0003-70397cbc rejected v0001-000d849b      0.9055    0.0136       stable                                     ok
2026-04 v0004-6d6693c4 promoted v0004-6d6693c4      0.9004    0.0115       stable                                     ok
2026-05 v0005-12c1ba7e rejected v0004-6d6693c4      0.8923    0.0127       stable                                     ok
2026-06 v0006-66427c9d rejected v0004-6d6693c4      0.8956    0.0051       stable                                     ok
2026-07 v0007-556600e2 promoted v0007-556600e2      0.8912    0.0135        alert drift alert; missing-data alert: news2
2026-08            NaN  skipped v0007-556600e2      0.9000    0.0127       stable                                     ok
2026-09 v0008-3f3d4d8b rejected v0007-556600e2      0.8902    0.0095       stable                                     ok
2026-10 v0009-09f49059 promoted v0009-09f49059      0.8934    0.0218       stable                                     ok
2026-11 v0010-bf67b930 rejected v0009-09f49059      0.8925    0.0220       stable                                     ok
2026-12 v0011-d29ea4f0 rejected v0009-09f49059      0.8929    0.0185       stable                                     ok
{
  "months": 12,
  "promotions": 4,
  "rejections": 7,
  "skipped": 1,
  "rollbacks": 0,
  "mean_live_auroc": 0.8978,
  "mean_baseline_live_auroc": 0.8436,
  "mean_live_ece": 0.0131,
  "mean_frozen_live_auroc": 0.8978,
  "mean_frozen_live_ece": 0.0137
}
```

The full month-by-month report, with every gate reason, is in [reports/lifecycle.md](reports/lifecycle.md).

### What the gate decided, and why (`ae-mlops registry`, then v0010's stored gate record from its `metadata.json`, shown as a table)

```
  v0001-000d849b  logistic  for 2026-01  hold-out AUROC 0.9092  data 36f28a44b0c3  gate pass
  v0002-d4fdb4f1  logistic  for 2026-02  hold-out AUROC 0.9093  data a38ac20d0e7d  gate fail
  ...
  v0007-556600e2  logistic  for 2026-07  hold-out AUROC 0.8955  data e402a0cf9112  gate pass
  v0008-3f3d4d8b  logistic  for 2026-09  hold-out AUROC 0.9001  data 563a8cdcb93b  gate fail
* v0009-09f49059  logistic  for 2026-10  hold-out AUROC 0.8902  data 31fbbd98bd94  gate pass
  v0010-bf67b930  logistic  for 2026-11  hold-out AUROC 0.8933  data b6df34e8df50  gate fail
  v0011-d29ea4f0  logistic  for 2026-12  hold-out AUROC 0.8922  data cb27328d1236  gate fail
```

```
data_quality              pass  worst null rate news2=2.4% (limit 10%)
beats_baseline            pass  AUROC 0.8933 vs baseline 0.8355 (gain +0.0578, need +0.02)
calibration               pass  ECE 0.0218 (limit 0.03)
subgroup_floor            pass  worst subgroup age 80+ AUROC 0.8315 (floor 0.7)
non_inferior_to_champion  pass  AUROC difference -0.0000 (95% CI -0.0002 to +0.0001; margin -0.01)
worth_replacing           FAIL  no significant gain and champion only 1 month(s) old
```

### The data-quality incident (`ae-mlops validate --month 2026-07` and `ae-mlops drift --month 2026-07`)

```
4576 in, 4561 out, 3 issues (worst: warning)
  [info] duplicates attendance_id: duplicate records dropped (14 rows)
  [warning] range age: outside [0, 110] quarantined (1 rows)
  [warning] null_rate news2: null rate 11.4% above 5%
null rates: {"news2": 0.1142, "imd_decile": 0.0088}

feature                      PSI  null ref  null now  status
triage_category           0.0148     0.000     0.000  stable
complaint_group           0.0093     0.000     0.000  stable
news2                     0.0059     0.020     0.114  stable
...
prediction PSI 0.0110; overall: alert
```

### Scoring one patient, and refusing a bad request (`ae-mlops score`, documentation links trimmed)

```
{
  "attendance_id": "ED-DEMO-1",
  "model_version": "v0009-09f49059",
  "admission_probability": 0.9873,
  "flag_for_bed_team": true
}

2 validation errors for TriageAttendance
age
  Input should be less than or equal to 110 [type=less_than_equal, input_value=140, input_type=int]
triage_colour
  Extra inputs are not permitted [type=extra_forbidden, input_value='red', input_type=str]
```

### Rollback drill (`ae-mlops rollback`, then `ae-mlops audit`)

```
champion rolled back: v0009-09f49059 -> v0007-556600e2
2026-12-01T09:24:26+00:00  champion: None -> v0001-000d849b  (gate passed for 2026-01)
2026-12-01T09:24:36+00:00  champion: v0001-000d849b -> v0004-6d6693c4  (gate passed for 2026-04)
2026-12-01T09:24:46+00:00  champion: v0004-6d6693c4 -> v0007-556600e2  (gate passed for 2026-07)
2026-12-01T09:24:53+00:00  champion: v0007-556600e2 -> v0009-09f49059  (gate passed for 2026-10)
2026-12-01T09:25:15+00:00  champion: v0009-09f49059 -> v0007-556600e2  (rollback: drill: bed team reports odd scores)
```

## 📊 Key findings

1. **The model is clearly worth having.** Live AUROC averaged **0.898** against **0.844** for the triage-rule baseline. If the bed team can act on the top 20% of patients by risk, the model's list was 83-90% correct on the hold-out months against 76-84% for the rule.
2. **Retraining every month bought nothing in accuracy, and I say so.** The January model, never retrained, averaged the same live AUROC (0.8978) and a similar calibration error (0.0137 vs 0.0131). In this hospital the relationships the model relies on hardly changed. The lifecycle's value here was safety, not accuracy.
3. **The gate stopped churn.** Without the "worth replacing" rule, 11 near-identical models would have gone live in 12 months; with it, 4 did (January, then every third month when the champion became stale). Seven candidates were rejected with a written reason.
4. **The data-quality incident was caught by the right check.** In July, NEWS2 went missing for 11.4% of patients. PSI on NEWS2 was only 0.006 (PSI ignores missing values), so a PSI-only monitor would have missed it; the missing-rate-jump check raised the alert, July was excluded from later training windows, and August's retrain was skipped because its hold-out month could not be trusted.
5. **Concept drift showed up in calibration, not ranking.** After the same-day emergency care unit opened in October, live AUROC barely moved but calibration error rose from about 0.010 to 0.022. It stayed under the 0.03 gate limit, so no action was forced, but this is the metric to watch.
6. **Logistic regression beat gradient boosting on the selection month every time** (for example 0.9021 vs 0.8979 for January's candidate). The synthetic admission process is logistic, so this is expected; it is reported rather than hidden.
7. **PSI never crossed 0.10 for any feature**, even after the treatment centre took 45% of minor walk-ins. Diverting about 13% of attendances moves the triage mix by too little for PSI to call it a shift. Monitoring thresholds need tuning to the changes a hospital actually cares about.

![Feature drift by month](reports/drift_psi.png)

## 🏗 Project structure

```
ae-admission-mlops/
├── src/ae_admission_mlops/
│   ├── config.py          thresholds and settings (env-overridable)
│   ├── generator.py       synthetic monthly ED extracts with four drift events
│   ├── validation.py      data contract and quarantine
│   ├── fingerprint.py     dataset identity
│   ├── features.py        triage-time features, leakage-safe preprocessing
│   ├── models.py          baseline, logistic, GBM, Platt calibration
│   ├── evaluation.py      AUROC, ECE, capacity metrics, subgroups, bootstrap
│   ├── gate.py            promotion checks
│   ├── registry.py        immutable registry, aliases, audit, rollback
│   ├── drift.py           PSI and missing-rate monitoring
│   ├── lifecycle.py       the monthly loop
│   ├── reporting.py       Markdown/JSON report and charts
│   ├── schemas.py         validated scoring request/response
│   ├── logging_utils.py   JSON logs
│   └── cli.py             ae-mlops command
├── tests/                 61 tests
├── reports/               lifecycle.md, lifecycle.json, charts (from the run above)
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **MLOps fundamentals:** data contracts, dataset fingerprints, immutable versioned artefacts with integrity checks, aliases with an audit trail, promotion gates, shadow deployment, drift monitoring and rollback.
- **Honest evaluation:** time-based splits, a simple baseline in every comparison, calibration measured and corrected, subgroup checks, paired bootstrap confidence intervals, and a never-retrained counterfactual to test whether the pipeline itself adds value.
- **Production engineering in Python:** typed dataclasses and Pydantic models, custom exceptions, atomic writes, structured logging, environment configuration, a CLI.
- **Testing:** 61 tests including property-based tests, a tampering test, and an end-to-end run through a data-quality incident. The tests found a real bug (repeated rollbacks bouncing forward), now fixed.
- **Judgement in a clinical setting:** every model swap has a cost, missing data is not quietly imputed, and the write-up says plainly where the machinery did and did not help.

## 🧪 Running tests

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q
```

## 📄 License

MIT. See [LICENSE](LICENSE). Wyvern Valley NHS Trust is not a real organisation and all patient data is synthetic.
