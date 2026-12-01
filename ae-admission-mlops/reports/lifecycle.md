# Lifecycle report

| Month | Candidate | Gate | Champion | Live AUROC | Live ECE | Frozen Jan model AUROC | Baseline AUROC | Drift | Action |
|---|---|---|---|---:|---:|---:|---:|---|---|
| 2026-01 | v0001-000d849b | promoted | v0001-000d849b | 0.9092 | 0.0085 | 0.9092 | 0.8592 | stable | ok |
| 2026-02 | v0002-d4fdb4f1 | rejected | v0001-000d849b | 0.9102 | 0.0079 | 0.9102 | 0.8594 | stable | ok |
| 2026-03 | v0003-70397cbc | rejected | v0001-000d849b | 0.9055 | 0.0136 | 0.9055 | 0.8616 | stable | ok |
| 2026-04 | v0004-6d6693c4 | promoted | v0004-6d6693c4 | 0.9004 | 0.0115 | 0.9003 | 0.8473 | stable | ok |
| 2026-05 | v0005-12c1ba7e | rejected | v0004-6d6693c4 | 0.8923 | 0.0127 | 0.8923 | 0.8371 | stable | ok |
| 2026-06 | v0006-66427c9d | rejected | v0004-6d6693c4 | 0.8956 | 0.0051 | 0.8958 | 0.8396 | stable | ok |
| 2026-07 | v0007-556600e2 | promoted | v0007-556600e2 | 0.8912 | 0.0135 | 0.8914 | 0.8331 | alert | drift alert; missing-data alert: news2 |
| 2026-08 | nan | skipped | v0007-556600e2 | 0.9000 | 0.0127 | 0.9002 | 0.8487 | stable | ok |
| 2026-09 | v0008-3f3d4d8b | rejected | v0007-556600e2 | 0.8902 | 0.0095 | 0.8903 | 0.8386 | stable | ok |
| 2026-10 | v0009-09f49059 | promoted | v0009-09f49059 | 0.8934 | 0.0218 | 0.8930 | 0.8353 | stable | ok |
| 2026-11 | v0010-bf67b930 | rejected | v0009-09f49059 | 0.8925 | 0.0220 | 0.8922 | 0.8285 | stable | ok |
| 2026-12 | v0011-d29ea4f0 | rejected | v0009-09f49059 | 0.8929 | 0.0185 | 0.8930 | 0.8352 | stable | ok |

## Gate decisions

- **2026-01** (promoted): all checks passed
- **2026-02** (rejected): worth_replacing: no significant gain and champion only 1 month(s) old
- **2026-03** (rejected): worth_replacing: no significant gain and champion only 2 month(s) old
- **2026-04** (promoted): all checks passed
- **2026-05** (rejected): worth_replacing: no significant gain and champion only 1 month(s) old
- **2026-06** (rejected): worth_replacing: no significant gain and champion only 2 month(s) old
- **2026-07** (promoted): all checks passed
- **2026-08** (skipped): hold-out month 2026-07 failed data quality
- **2026-09** (rejected): worth_replacing: no significant gain and champion only 2 month(s) old
- **2026-10** (promoted): all checks passed
- **2026-11** (rejected): worth_replacing: no significant gain and champion only 1 month(s) old
- **2026-12** (rejected): worth_replacing: no significant gain and champion only 2 month(s) old

## Summary

```json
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
