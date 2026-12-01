"""The promotion gate: explicit, named checks that a candidate must pass on the most recent
labelled month before it may replace the champion."""

from __future__ import annotations

from dataclasses import dataclass

from .config import GateThresholds
from .evaluation import Metrics


@dataclass(frozen=True)
class GateCheck:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class GateDecision:
    promote: bool
    checks: tuple[GateCheck, ...]

    @property
    def failures(self) -> list[GateCheck]:
        return [c for c in self.checks if not c.passed]

    def reason(self) -> str:
        if self.promote:
            return "all checks passed"
        return "; ".join(f"{c.name}: {c.detail}" for c in self.failures)


def evaluate_gate(
    candidate: Metrics,
    baseline: Metrics,
    subgroups: dict[str, float],
    missing_rates: dict[str, float],
    thresholds: GateThresholds,
    champion: Metrics | None = None,
    auc_difference_ci: tuple[float, float, float] | None = None,
    champion_age_months: int | None = None,
) -> GateDecision:
    checks: list[GateCheck] = []

    worst_missing = max(missing_rates.items(), key=lambda kv: kv[1], default=("none", 0.0))
    checks.append(
        GateCheck(
            "data_quality",
            worst_missing[1] <= thresholds.max_missing_rate_any_feature,
            f"worst null rate {worst_missing[0]}={worst_missing[1]:.1%} "
            f"(limit {thresholds.max_missing_rate_any_feature:.0%})",
        )
    )

    gain = candidate.auroc - baseline.auroc
    checks.append(
        GateCheck(
            "beats_baseline",
            gain >= thresholds.min_auc_gain_over_baseline,
            f"AUROC {candidate.auroc:.4f} vs baseline {baseline.auroc:.4f} (gain {gain:+.4f}, "
            f"need {thresholds.min_auc_gain_over_baseline:+.2f})",
        )
    )

    checks.append(
        GateCheck(
            "calibration",
            candidate.ece <= thresholds.max_ece,
            f"ECE {candidate.ece:.4f} (limit {thresholds.max_ece})",
        )
    )

    worst_group = min(subgroups.items(), key=lambda kv: kv[1], default=("none", 1.0))
    checks.append(
        GateCheck(
            "subgroup_floor",
            worst_group[1] >= thresholds.min_subgroup_auc,
            f"worst subgroup {worst_group[0]} AUROC {worst_group[1]:.4f} "
            f"(floor {thresholds.min_subgroup_auc})",
        )
    )

    if champion is not None and auc_difference_ci is not None:
        mean, low, high = auc_difference_ci
        checks.append(
            GateCheck(
                "non_inferior_to_champion",
                low >= -thresholds.non_inferiority_margin,
                f"AUROC difference {mean:+.4f} (95% CI {low:+.4f} to {high:+.4f}; "
                f"margin -{thresholds.non_inferiority_margin})",
            )
        )

        # Avoid churn: swapping models has a cost (re-validation, clinical sign-off), so a
        # non-inferior candidate only replaces the champion when there is a reason to.
        reasons = []
        if low > 0:
            reasons.append("significantly better AUROC")
        if champion.ece > thresholds.max_ece:
            reasons.append(f"champion ECE {champion.ece:.4f} above limit")
        age = champion_age_months or 0
        if age >= thresholds.max_champion_age_months:
            reasons.append(f"champion is {age} months old")
        checks.append(
            GateCheck(
                "worth_replacing",
                bool(reasons),
                "; ".join(reasons) or f"no significant gain and champion only {age} month(s) old",
            )
        )

    return GateDecision(all(c.passed for c in checks), tuple(checks))
