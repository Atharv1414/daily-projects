"""Watching for the day the guarantee stops holding.

Conformal risk control promises a miss rate under exchangeability: the welds it is used on have to
look like the welds it was calibrated on. A new wire supplier breaks that. This module measures
how far the process has moved, and what the promise is worth afterwards.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def population_stability_index(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    """PSI between two samples of one feature. Above 0.2 is the usual "look at this" line."""
    reference = reference[~np.isnan(reference)]
    current = current[~np.isnan(current)]
    if reference.size == 0 or current.size == 0:
        return float("nan")
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    if edges.size < 3:
        return 0.0
    reference_share = np.histogram(reference, bins=edges)[0] / reference.size
    current_share = np.histogram(current, bins=edges)[0] / current.size
    floor = 1e-6
    reference_share = np.clip(reference_share, floor, None)
    current_share = np.clip(current_share, floor, None)
    ratio = np.log(current_share / reference_share)
    return float(np.sum((current_share - reference_share) * ratio))


def kolmogorov_smirnov(reference: np.ndarray, current: np.ndarray) -> float:
    """Two-sample KS statistic, written out to keep SciPy off the dependency list."""
    reference = np.sort(reference[~np.isnan(reference)])
    current = np.sort(current[~np.isnan(current)])
    if reference.size == 0 or current.size == 0:
        return float("nan")
    joined = np.sort(np.concatenate([reference, current]))
    reference_cdf = np.searchsorted(reference, joined, side="right") / reference.size
    current_cdf = np.searchsorted(current, joined, side="right") / current.size
    return float(np.max(np.abs(reference_cdf - current_cdf)))


@dataclass(frozen=True)
class DriftFinding:
    feature: str
    psi: float
    ks: float
    reference_mean: float
    current_mean: float

    @property
    def is_material(self) -> bool:
        return self.psi >= 0.2 or self.ks >= 0.1


def compare_periods(
    reference: np.ndarray,
    current: np.ndarray,
    columns: tuple[str, ...],
) -> list[DriftFinding]:
    """PSI and KS per feature, worst first."""
    findings: list[DriftFinding] = []
    for index, column in enumerate(columns):
        findings.append(
            DriftFinding(
                feature=column,
                psi=population_stability_index(reference[:, index], current[:, index]),
                ks=kolmogorov_smirnov(reference[:, index], current[:, index]),
                reference_mean=float(np.nanmean(reference[:, index])),
                current_mean=float(np.nanmean(current[:, index])),
            )
        )
    return sorted(findings, key=lambda finding: -finding.psi)


def render_findings(findings: list[DriftFinding], limit: int = 8) -> str:
    lines = [f"  {'feature':<24}{'PSI':>8}{'KS':>8}{'before':>12}{'after':>12}   material"]
    for finding in findings[:limit]:
        lines.append(
            f"  {finding.feature:<24}{finding.psi:>8.3f}{finding.ks:>8.3f}"
            f"{finding.reference_mean:>12.2f}{finding.current_mean:>12.2f}"
            f"   {'yes' if finding.is_material else 'no'}"
        )
    return "\n".join(lines)
