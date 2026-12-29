"""What a policy costs, in pounds, which is the only comparison the shop cares about."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import RiskSettings


@dataclass(frozen=True)
class PolicyCost:
    """The bill for one inspection policy over a set of welds."""

    name: str
    welds: int
    inspected: int
    inspection_rate: float
    defects: int
    defects_found: int
    defects_missed: int
    miss_rate: float
    inspection_cost_gbp: float
    escape_cost_gbp: float
    total_cost_gbp: float

    @property
    def cost_per_weld_gbp(self) -> float:
        return self.total_cost_gbp / self.welds if self.welds else 0.0


def cost_of_policy(
    name: str,
    inspected: np.ndarray,
    labels: np.ndarray,
    settings: RiskSettings,
) -> PolicyCost:
    """Inspections cost money; defects that get past cost a great deal more.

    An inspection that finds a defect still costs the inspection — the weld is cut out and redone
    either way — so the saving comes entirely from the escapes that do not happen.
    """
    inspected = inspected.astype(bool)
    defects = labels.astype(bool)
    found = int((defects & inspected).sum())
    missed = int((defects & ~inspected).sum())
    inspection_cost = float(inspected.sum()) * settings.inspection_cost_gbp
    escape_cost = float(missed) * settings.escape_cost_gbp
    return PolicyCost(
        name=name,
        welds=int(labels.size),
        inspected=int(inspected.sum()),
        inspection_rate=float(inspected.mean()) if labels.size else 0.0,
        defects=int(defects.sum()),
        defects_found=found,
        defects_missed=missed,
        miss_rate=float(missed / defects.sum()) if defects.sum() else 0.0,
        inspection_cost_gbp=inspection_cost,
        escape_cost_gbp=escape_cost,
        total_cost_gbp=inspection_cost + escape_cost,
    )


def cheapest_threshold(
    scores: np.ndarray, labels: np.ndarray, settings: RiskSettings, grid: int = 200
) -> tuple[float, PolicyCost]:
    """The threshold that minimises total cost, ignoring any promise about the miss rate.

    Useful as the other end of the argument: it is what a purely economic policy looks like, and
    the comparison shows what the guarantee is being bought for.
    """
    candidates = np.unique(np.quantile(scores, np.linspace(0, 1, grid)))
    best_threshold = 0.0
    best_cost: PolicyCost | None = None
    for threshold in candidates:
        cost = cost_of_policy("cheapest", scores >= threshold, labels, settings)
        if best_cost is None or cost.total_cost_gbp < best_cost.total_cost_gbp:
            best_cost = cost
            best_threshold = float(threshold)
    assert best_cost is not None
    return best_threshold, best_cost


def compare_policies(policies: list[PolicyCost], baseline: str = "inspect everything") -> str:
    """A small table, since this is the number the quality manager reads first."""
    lines = [
        f"  {'policy':<26}{'inspected':>11}{'missed':>8}{'miss rate':>11}"
        f"{'cost':>13}{'vs baseline':>13}",
    ]
    reference = next((p for p in policies if p.name == baseline), None)
    for policy in policies:
        difference = (
            f"{policy.total_cost_gbp - reference.total_cost_gbp:+,.0f}"
            if reference is not None
            else "-"
        )
        lines.append(
            f"  {policy.name:<26}{policy.inspection_rate:>10.1%}{policy.defects_missed:>8}"
            f"{policy.miss_rate:>10.2%}{policy.total_cost_gbp:>13,.0f}{difference:>13}"
        )
    return "\n".join(lines)
