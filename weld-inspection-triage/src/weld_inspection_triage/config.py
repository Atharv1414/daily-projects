"""Settings for the whole pipeline, in one place and with honest defaults."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class DataSettings:
    """How the shop floor behaves. Volumes are a year and a half of one fabrication shop."""

    seed: int = 20261229
    welds: int = 120_000
    machines: int = 6
    operators: int = 40
    welds_per_batch: int = 60
    start_month: str = "2025-07"
    months: int = 18
    #: Welds that really are defective, before drift.
    base_defect_rate: float = 0.042
    #: From this month a new wire supplier changes the process and the defect mix.
    supplier_change_month: int = 13
    #: Share of rows with a sensor dropout in at least one channel.
    missing_rate: float = 0.015
    #: Share of rows with a stuck or implausible sensor reading.
    sensor_fault_rate: float = 0.004


@dataclass(frozen=True)
class SplitSettings:
    """Leakage-safe splits.

    Welds in a batch are laid by the same operator on the same machine with the same wire, so a
    random split puts near-copies of a weld on both sides and flatters every model. Splits are by
    time first (the test set is the future) and by batch within the training period.
    """

    #: Months held back as the future test set.
    test_months: int = 4
    #: Share of the training period kept for calibrating the conformal threshold.
    calibration_share: float = 0.3


@dataclass(frozen=True)
class ActiveLearningSettings:
    """The labelling experiment: a radiograph costs money, so the budget is the point."""

    initial_labels: int = 600
    budget: int = 2_600
    batch_size: int = 400
    #: Committee size for query-by-committee.
    committee: int = 5
    seeds: tuple[int, ...] = (0, 1, 2)


@dataclass(frozen=True)
class RiskSettings:
    """What counts as acceptable, and what things cost."""

    #: The most defective welds allowed through unchecked, as a share of all defective welds.
    max_miss_rate: float = 0.10
    #: Confidence for the risk-control bound: the guarantee holds with probability 1 - delta.
    delta: float = 0.05
    #: What a radiographic inspection costs.
    inspection_cost_gbp: float = 45.0
    #: What a defect costs when it is not caught here: cutting out and rebuilding the joint at
    #: the next stage, averaged with the smaller number that reach site and cost far more.
    escape_cost_gbp: float = 850.0
    #: Guarantee levels to price up, so the shop can see what each promise costs.
    ladder: tuple[float, ...] = (0.02, 0.05, 0.10, 0.20, 0.30)


@dataclass(frozen=True)
class Settings:
    data: DataSettings = field(default_factory=DataSettings)
    splits: SplitSettings = field(default_factory=SplitSettings)
    active: ActiveLearningSettings = field(default_factory=ActiveLearningSettings)
    risk: RiskSettings = field(default_factory=RiskSettings)
    output_dir: Path = Path("docs")

    def with_welds(self, welds: int) -> Settings:
        """A smaller or larger shop, for tests and for quick runs."""
        from dataclasses import replace

        return replace(self, data=replace(self.data, welds=welds))
