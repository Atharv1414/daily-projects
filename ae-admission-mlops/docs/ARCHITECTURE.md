# Architecture

## Context

Wyvern Valley NHS Trust (fictional) wants an early warning for its bed-management team: at the
end of triage in the emergency department, estimate the probability that the patient will be
admitted, so that bed requests can start hours earlier for the most likely admissions. The
model itself is simple. The hard part is keeping it safe month after month while the department
changes around it: a new urgent treatment centre takes minor cases away, an electronic-record
upgrade silently stops recording a key vital-signs score, and a same-day emergency care unit
changes what "admitted" means for chest pain. This project is the MLOps machinery around the
model.

## Components

```mermaid
flowchart TB
    G[generator.py<br/>monthly ED extracts<br/>with drift events] --> V[validation.py<br/>data contract, quarantine]
    V --> W{window builder<br/>train M-12..M-3<br/>calibrate M-2, hold out M-1}
    W --> T[models.py<br/>logistic + GBM candidates<br/>Platt recalibration]
    W --> B[TriageBaseline]
    T & B --> E[evaluation.py<br/>AUROC, ECE, capacity precision,<br/>subgroups, paired bootstrap]
    E --> GATE[gate.py<br/>6 named checks]
    T --> FP[fingerprint.py<br/>sha256 of training rows]
    GATE & FP --> R[(registry.py<br/>immutable versions,<br/>checksums, aliases,<br/>audit.jsonl)]
    R -- champion --> S[serve month M]
    R -- previous champion --> SH[shadow scoring]
    S & SH --> MON[drift.py<br/>PSI, missing-rate jumps,<br/>prediction PSI]
    S & SH --> RB{post-deployment guard<br/>auto-rollback}
    RB --> R
    MON & E --> REP[reporting.py<br/>lifecycle.md / .json / charts]
    CLI[cli.py] --> R & S & MON & V
```

| Module | Responsibility |
|---|---|
| `config.py` | Every threshold that decides what reaches patients, overridable by environment variables |
| `generator.py` | Seeded monthly extracts with realistic messiness and four operational changes |
| `validation.py` | Schema, types, ranges, allowed values, duplicates, null-rate warn/error levels |
| `fingerprint.py` | Order-insensitive SHA-256 identity of the exact training rows |
| `features.py` | Triage-time features and the leakage-safe preprocessing pipeline |
| `models.py` | Triage-rule baseline, logistic regression, gradient boosting, Platt calibration |
| `evaluation.py` | Discrimination, calibration, capacity metrics, subgroups, paired bootstrap |
| `gate.py` | Named, explainable promotion checks |
| `registry.py` | Write-once versions, checksummed loading, aliases, audit log, stack-based rollback |
| `drift.py` | PSI for numeric and categorical features, missing-rate jumps, overall status |
| `lifecycle.py` | The monthly loop: validate, train, gate, register, serve, shadow, monitor, guard |
| `schemas.py`, `cli.py` | Validated single-patient scoring and operational commands |

## Key decisions and trade-offs

**1. Time-based windows, never random splits.** Training uses months M-12 to M-3, model choice
and recalibration use M-2, and the gate uses M-1. Random splits would leak future case mix into
training and overstate performance. *Cost:* each decision is based on one month (about 4,500 to
5,800 attendances), so the gate uses a paired bootstrap rather than a point estimate.

**2. A triage-rule baseline in every comparison.** The admission rate by triage category and
arrival mode is what a nurse-in-charge would estimate. The model must beat it by at least 0.02
AUROC on the hold-out month or it is not worth its operational cost. It beat it by 0.04
to 0.06 on every hold-out month in 2026.

**3. The gate has an anti-churn rule.** A candidate that is merely non-inferior does not replace
the champion unless the champion is at least three months old, is badly calibrated, or the
candidate is significantly better (bootstrap CI above zero). Every swap of a clinical model
needs re-validation and sign-off; without this rule the loop would promote 11 near-identical
models in 12 months. *Trade-off:* a slowly degrading champion can survive up to three months.

**4. Bad months are excluded, not imputed.** When the NEWS2 null rate in a month breaks the
gate limit (10%), that month is dropped from training windows, and if it is the hold-out month,
the retrain is skipped because there is no trustworthy yardstick. *Rejected:* imputing NEWS2
(the model would learn that "missing" means "ambulance") and blocking all retraining until the
bad month ages out of the window (ten months without a retrain).

**5. The registry is a directory of write-once folders.** Version ids combine a sequence number
with the model's content hash; files are made read-only; loading re-checks the SHA-256 and
refuses a tampered model. Aliases are replaced atomically (`os.replace`) and every change goes
to an append-only audit log. *Rejected:* MLflow (excellent, but a server and a database for what
the project needs to show) and mutable "latest" files.

**6. Rollback is a stack, not "the previous value".** A first implementation rolled back to the
alias's previous value; the test suite showed that a second rollback then bounced forward to
the version just rolled back from. Treating promotions as pushes and rollbacks as pops makes
repeated rollbacks walk further into the past.

**7. PSI plus missing-rate checks, not PSI alone.** PSI on NEWS2 during the record-system
incident was only 0.006 because PSI ignores missing values by design; the separate
missing-rate-jump check is what raised the alert. Monitoring for one signal would have missed it.

**8. Shadow scoring of the previous champion.** Every live month is also scored by the previous
champion. If a newly promoted model does clearly worse on live data (mean paired-bootstrap
AUROC drop above 0.01), the alias rolls back automatically. It did not trigger in 2026, which
is the expected outcome when the gate works; the CLI `rollback` command was exercised as a
drill instead.

**9. pickle with checksums rather than a portable format.** sklearn pipelines are pickled for
fidelity. Because unpickling runs code, the registry only loads files it wrote itself and whose
checksum still matches. ONNX export would remove that risk at the cost of conversion work.

## Testing

61 pytest tests: unit tests for every module, property-based tests with Hypothesis
(fingerprints are invariant to any row shuffle; PSI is never negative), parameterised gate tests
that each check can block a promotion on its own, registry tests for immutability, tampering,
audit and repeated rollback, leakage tests that the imputer only sees training rows, an
end-to-end lifecycle test over the data-quality incident, and CLI tests for every command
including invalid scoring input.

## Known limitations and next steps

* One synthetic hospital whose admission process is logistic by construction, which is why
  logistic regression beats gradient boosting every month. Real data would need the comparison
  repeated.
* Outcomes are assumed available at month end. In practice admission outcomes arrive within a
  day but coded diagnoses take weeks; monitoring would need label-delay handling.
* The subgroup floor checks discrimination only; calibration by subgroup (for example by
  deprivation quintile) should be added before clinical use.
* No serving API: scoring is a CLI call. A FastAPI wrapper around `TriageAttendance` would be
  the next step, with the registry alias read at start-up.
