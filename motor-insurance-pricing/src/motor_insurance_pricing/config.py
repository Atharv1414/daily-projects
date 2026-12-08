"""Settings for a run. Every number that changes results lives here, with its reason."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


class PricingError(Exception):
    """Base class for errors raised by this package."""


class DataValidationError(PricingError):
    """The input data breaks a rule the models depend on."""


class NotFittedError(PricingError):
    """A model was used before it was trained."""


@dataclass(frozen=True)
class Loadings:
    """How a pure premium (expected claims cost) becomes a price the customer pays."""

    expense_per_policy: float = 62.0  # admin, claims handling overheads (GBP)
    commission_rate: float = 0.12  # broker / price comparison site share of the net premium
    profit_margin: float = 0.05  # target margin on the net premium
    ipt_rate: float = 0.12  # UK Insurance Premium Tax (standard rate)


@dataclass(frozen=True)
class Settings:
    seed: int = 7
    policies_per_year: int = 40_000
    first_year: int = 2021
    last_year: int = 2025
    # Temporal split: fit on the past, tune on the next year, report on the year after.
    train_years: tuple[int, ...] = (2021, 2022, 2023)
    validation_year: int = 2024
    test_year: int = 2025
    # Claims above this are capped for severity modelling; the excess is spread back as a
    # flat loading so the book still prices for large losses.
    large_loss_cap: float = 100_000.0
    bootstrap_samples: int = 200
    loadings: Loadings = field(default_factory=Loadings)
    output_dir: Path = Path("reports")

    @classmethod
    def from_env(cls) -> Settings:
        """Overrides for quick runs: MOTOR_POLICIES_PER_YEAR, MOTOR_SEED, MOTOR_BOOTSTRAP."""
        base = cls()
        return cls(
            seed=int(os.environ.get("MOTOR_SEED", base.seed)),
            policies_per_year=int(
                os.environ.get("MOTOR_POLICIES_PER_YEAR", base.policies_per_year)
            ),
            bootstrap_samples=int(os.environ.get("MOTOR_BOOTSTRAP", base.bootstrap_samples)),
        )

    def __post_init__(self) -> None:
        years = set(self.train_years) | {self.validation_year, self.test_year}
        if len(years) != len(self.train_years) + 2:
            raise PricingError("train, validation and test years must not overlap")
        if max(self.train_years) >= self.validation_year or self.validation_year >= self.test_year:
            raise PricingError("splits must run forward in time: train < validation < test")
        if self.policies_per_year < 100:
            raise PricingError("need at least 100 policies per year")
