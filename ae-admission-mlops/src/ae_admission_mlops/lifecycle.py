"""The monthly MLOps loop, replayed over 2026 on synthetic data.

At the start of each deployment month M (labels are known up to M-1):

1. **Validate** every month in the window against the data contract. Months whose null rates
   break the gate limit are excluded from training; if the hold-out month itself is bad, the
   retrain is skipped (no trustworthy yardstick).
2. **Train** a logistic regression and a gradient-boosted model on M-12..M-3, pick the better one
   on the calibration month M-2 and recalibrate it there.
3. **Gate** the candidate on the hold-out month M-1 against the triage-rule baseline and the
   current champion (paired bootstrap), plus calibration, subgroup and data-quality checks.
4. **Register** every candidate (with its fingerprint and gate result); promote only on a pass.
5. **Serve and monitor** month M: score with the champion, shadow-score the previous champion,
   measure feature and prediction drift against the champion's stored reference sample, and
   compute live performance once outcomes arrive.
6. **Guard**: if a newly promoted champion does clearly worse than its predecessor on live data,
   roll the alias back automatically.
"""

from __future__ import annotations

import io
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .config import Settings
from .drift import feature_drift, missing_rate_jumps, overall_status, psi_numeric
from .evaluation import (
    evaluate,
    paired_bootstrap_auc_difference,
    subgroup_auroc,
)
from .fingerprint import fingerprint
from .gate import evaluate_gate
from .generator import FIRST_MONTH, generate_month
from .logging_utils import get_logger, log_event
from .models import AdmissionModel, TriageBaseline, fit_model
from .registry import ModelRegistry
from .validation import ValidationReport, validate

LOGGER = get_logger(__name__)
REFERENCE_FILE = "reference_sample.csv"


@dataclass
class MonthRecord:
    month: str
    holdout_month: str
    excluded_months: list[str] = field(default_factory=list)
    candidate: str | None = None
    candidate_kind: str | None = None
    gate: str = "skipped"
    gate_reason: str = ""
    holdout_auroc: float | None = None
    baseline_holdout_auroc: float | None = None
    champion: str | None = None
    live_auroc: float | None = None
    live_ece: float | None = None
    live_precision_at_capacity: float | None = None
    baseline_live_auroc: float | None = None
    shadow: str | None = None
    shadow_live_auroc: float | None = None
    frozen_live_auroc: float | None = None
    frozen_live_ece: float | None = None
    drift_status: str = "n/a"
    max_psi_feature: str = ""
    max_psi: float = 0.0
    prediction_psi: float = 0.0
    missing_jumps: list[str] = field(default_factory=list)
    action: str = ""


@dataclass
class LifecycleResult:
    records: list[MonthRecord]
    registry_root: str

    def as_frame(self) -> pd.DataFrame:
        return pd.DataFrame([asdict(r) for r in self.records])


class MonthlyData:
    """Generates, validates and caches months on demand."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._cache: dict[str, tuple[pd.DataFrame, ValidationReport]] = {}

    def get(self, month: pd.Period) -> tuple[pd.DataFrame, ValidationReport]:
        key = str(month)
        if key not in self._cache:
            raw = generate_month(
                month, n=self.settings.attendances_per_month, seed=self.settings.seed
            )
            self._cache[key] = validate(raw)
        return self._cache[key]


def _window(month: pd.Period, train_months: int) -> tuple[list[pd.Period], pd.Period, pd.Period]:
    holdout = month - 1
    calibration = month - 2
    first = max(month - 2 - train_months, FIRST_MONTH)
    train = list(pd.period_range(first, month - 3, freq="M"))
    return train, calibration, holdout


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), 4)


def _reference_sample(frame: pd.DataFrame, seed: int, size: int = 3000) -> bytes:
    sample = frame.sample(n=min(size, len(frame)), random_state=seed)
    buffer = io.StringIO()
    sample.to_csv(buffer, index=False)
    return buffer.getvalue().encode()


def _load_reference(registry: ModelRegistry, version: str) -> pd.DataFrame:
    raw = registry.read_file(version, REFERENCE_FILE).decode()
    frame = pd.read_csv(io.StringIO(raw), parse_dates=["arrival_at"])
    frame["care_home"] = frame["care_home"].astype(bool)
    return frame


def train_and_gate(
    month: pd.Period,
    data: MonthlyData,
    registry: ModelRegistry,
    settings: Settings,
    record: MonthRecord,
) -> None:
    train_months, calibration_month, holdout_month = _window(month, settings.train_months)
    limit = settings.gate.max_missing_rate_any_feature

    holdout, holdout_report = data.get(holdout_month)
    if max(holdout_report.null_rates.values()) > limit or not holdout_report.ok:
        record.gate = "skipped"
        record.gate_reason = f"hold-out month {holdout_month} failed data quality"
        record.excluded_months.append(str(holdout_month))
        return

    usable: list[pd.DataFrame] = []
    rates: dict[str, float] = {}
    for m in train_months:
        frame, report = data.get(m)
        if max(report.null_rates.values()) > limit or not report.ok:
            record.excluded_months.append(str(m))
            continue
        usable.append(frame)
        for column, rate in report.null_rates.items():
            rates[column] = max(rates.get(column, 0.0), rate)
    train = pd.concat(usable, ignore_index=True)
    calibration, _ = data.get(calibration_month)

    candidates: dict[str, AdmissionModel] = {
        kind: fit_model(kind, train, calibration, settings.seed)  # type: ignore[arg-type]
        for kind in ("logistic", "gbm")
    }
    y_cal = calibration["admitted"].astype(int).to_numpy()
    selection = {
        kind: evaluate(y_cal, model.predict_proba(calibration)).auroc
        for kind, model in candidates.items()
    }
    kind = max(selection, key=lambda k: selection[k])
    candidate = candidates[kind]

    baseline = TriageBaseline().fit(train)
    y_hold = holdout["admitted"].astype(int).to_numpy()
    p_candidate = candidate.predict_proba(holdout)
    m_candidate = evaluate(y_hold, p_candidate, settings.capacity_share)
    m_baseline = evaluate(y_hold, baseline.predict_proba(holdout), settings.capacity_share)
    subgroups = subgroup_auroc(holdout, p_candidate)

    champion_version = registry.alias("champion")
    m_champion = None
    difference = None
    champion_age = None
    if champion_version:
        trained_for = registry.get(champion_version).metadata["trained_for_month"]
        champion_age = (month - pd.Period(trained_for, freq="M")).n
        champion: AdmissionModel = registry.load(champion_version)
        p_champion = champion.predict_proba(holdout)
        m_champion = evaluate(y_hold, p_champion, settings.capacity_share)
        difference = paired_bootstrap_auc_difference(
            y_hold, p_candidate, p_champion, settings.bootstrap_resamples, settings.seed
        )

    decision = evaluate_gate(
        m_candidate,
        m_baseline,
        subgroups,
        rates,
        settings.gate,
        m_champion,
        difference,
        champion_age,
    )
    fp = fingerprint(train)
    metadata: dict[str, Any] = {
        "model_kind": kind,
        "trained_for_month": str(month),
        "train_months": [str(m) for m in train_months if str(m) not in record.excluded_months],
        "excluded_months": record.excluded_months,
        "calibration_month": str(calibration_month),
        "holdout_month": str(holdout_month),
        "train_fingerprint": fp.sha256,
        "train_rows": fp.rows,
        "selection_auroc_on_calibration": {k: round(v, 4) for k, v in selection.items()},
        "holdout_metrics": m_candidate.as_dict(),
        "baseline_holdout_metrics": m_baseline.as_dict(),
        "subgroup_auroc": subgroups,
        "gate": {
            "promote": decision.promote,
            "checks": [asdict(c) for c in decision.checks],
        },
    }
    entry = registry.register(
        candidate, metadata, {REFERENCE_FILE: _reference_sample(train, settings.seed)}
    )
    record.candidate = entry.version
    record.candidate_kind = kind
    record.holdout_auroc = _round(m_candidate.auroc)
    record.baseline_holdout_auroc = _round(m_baseline.auroc)
    record.gate_reason = decision.reason()
    if decision.promote:
        registry.set_alias("champion", entry.version, reason=f"gate passed for {month}")
        record.gate = "promoted"
    else:
        record.gate = "rejected"
    log_event(LOGGER, "gate", month=str(month), candidate=entry.version, decision=record.gate)


def serve_and_monitor(
    month: pd.Period,
    data: MonthlyData,
    registry: ModelRegistry,
    settings: Settings,
    record: MonthRecord,
    previous_champion: str | None,
    frozen: str | None = None,
) -> None:
    champion_version = registry.alias("champion")
    if champion_version is None:
        record.action = "no champion yet"
        return
    live, _ = data.get(month)
    y = live["admitted"].astype(int).to_numpy()
    champion: AdmissionModel = registry.load(champion_version)
    p_live = champion.predict_proba(live)
    metrics = evaluate(y, p_live, settings.capacity_share)
    record.champion = champion_version
    record.live_auroc = _round(metrics.auroc)
    record.live_ece = _round(metrics.ece)
    record.live_precision_at_capacity = _round(metrics.precision_at_capacity)

    if frozen:
        # Counterfactual: the first model, never retrained.
        p_frozen = registry.load(frozen).predict_proba(live)
        frozen_metrics = evaluate(y, p_frozen, settings.capacity_share)
        record.frozen_live_auroc = _round(frozen_metrics.auroc)
        record.frozen_live_ece = _round(frozen_metrics.ece)

    reference = _load_reference(registry, champion_version)
    baseline = TriageBaseline().fit(reference)
    record.baseline_live_auroc = _round(evaluate(y, baseline.predict_proba(live)).auroc)
    drifts = feature_drift(reference, live, settings.drift)
    worst = max(drifts, key=lambda d: d.psi)
    record.max_psi_feature, record.max_psi = worst.feature, worst.psi
    record.prediction_psi = round(psi_numeric(champion.predict_proba(reference), p_live), 4)
    record.missing_jumps = missing_rate_jumps(drifts)
    record.drift_status = overall_status(drifts, record.prediction_psi, settings.drift)

    shadow_version = previous_champion if previous_champion != champion_version else None
    if shadow_version:
        shadow: AdmissionModel = registry.load(shadow_version)
        p_shadow = shadow.predict_proba(live)
        record.shadow = shadow_version
        record.shadow_live_auroc = _round(evaluate(y, p_shadow).auroc)
        if record.gate == "promoted":
            mean, low, _ = paired_bootstrap_auc_difference(
                y, p_live, p_shadow, settings.bootstrap_resamples, settings.seed
            )
            if mean < -settings.rollback_auc_drop and low < 0:
                target = registry.rollback(
                    "champion", reason=f"live AUROC {mean:+.4f} vs previous in {month}"
                )
                record.action = f"rolled back to {target}"
                return
    actions = []
    if record.drift_status == "alert":
        actions.append("drift alert")
    if record.missing_jumps:
        actions.append("missing-data alert: " + ", ".join(record.missing_jumps))
    record.action = "; ".join(actions) or "ok"


def run_lifecycle(
    settings: Settings,
    start: pd.Period | str = "2026-01",
    end: pd.Period | str = "2026-12",
) -> LifecycleResult:
    data = MonthlyData(settings)
    registry = ModelRegistry(settings.registry_dir)
    records: list[MonthRecord] = []
    frozen: str | None = None
    for month in pd.period_range(start, end, freq="M"):
        record = MonthRecord(month=str(month), holdout_month=str(month - 1))
        previous = registry.alias("champion")
        train_and_gate(month, data, registry, settings, record)
        frozen = frozen or registry.alias("champion")
        serve_and_monitor(month, data, registry, settings, record, previous, frozen)
        records.append(record)
    return LifecycleResult(records, str(registry.root))


def summarise(result: LifecycleResult) -> dict[str, Any]:
    frame = result.as_frame()
    served = frame.dropna(subset=["live_auroc"])
    return {
        "months": len(frame),
        "promotions": int((frame["gate"] == "promoted").sum()),
        "rejections": int((frame["gate"] == "rejected").sum()),
        "skipped": int((frame["gate"] == "skipped").sum()),
        "rollbacks": int(frame["action"].str.startswith("rolled back").sum()),
        "mean_live_auroc": round(float(served["live_auroc"].mean()), 4),
        "mean_baseline_live_auroc": round(float(served["baseline_live_auroc"].mean()), 4),
        "mean_live_ece": round(float(np.mean(served["live_ece"])), 4),
        "mean_frozen_live_auroc": round(float(served["frozen_live_auroc"].mean()), 4),
        "mean_frozen_live_ece": round(float(served["frozen_live_ece"].mean()), 4),
    }
