"""Settings, read from environment variables with safe defaults.

Every threshold that decides whether a model reaches patients lives here, so a reviewer can see
the whole policy in one place.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env_float(name: str, default: float) -> float:
    value = os.environ.get(name)
    return default if value is None else float(value)


def _env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    return default if value is None else int(value)


@dataclass(frozen=True)
class GateThresholds:
    """Rules a candidate must pass on the most recent labelled month before promotion."""

    min_auc_gain_over_baseline: float = 0.02
    non_inferiority_margin: float = 0.01  # lower CI bound of (candidate - champion) AUROC
    max_ece: float = 0.03
    min_subgroup_auc: float = 0.70
    max_missing_rate_any_feature: float = 0.10
    max_champion_age_months: int = 3  # replace a champion at least this often


@dataclass(frozen=True)
class DriftThresholds:
    psi_warn: float = 0.10
    psi_alert: float = 0.25


@dataclass(frozen=True)
class Settings:
    artifacts_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("AE_MLOPS_ARTIFACTS", "artifacts"))
    )
    seed: int = field(default_factory=lambda: _env_int("AE_MLOPS_SEED", 2026))
    attendances_per_month: int = field(
        default_factory=lambda: _env_int("AE_MLOPS_ATTENDANCES_PER_MONTH", 5200)
    )
    train_months: int = field(default_factory=lambda: _env_int("AE_MLOPS_TRAIN_MONTHS", 10))
    bootstrap_resamples: int = field(default_factory=lambda: _env_int("AE_MLOPS_BOOTSTRAP", 300))
    capacity_share: float = field(
        default_factory=lambda: _env_float("AE_MLOPS_CAPACITY_SHARE", 0.20)
    )
    rollback_auc_drop: float = field(
        default_factory=lambda: _env_float("AE_MLOPS_ROLLBACK_AUC_DROP", 0.01)
    )
    gate: GateThresholds = field(default_factory=GateThresholds)
    drift: DriftThresholds = field(default_factory=DriftThresholds)

    @property
    def registry_dir(self) -> Path:
        return self.artifacts_dir / "registry"
