"""Settings. Everything a run depends on is here, so a result can be traced to its inputs."""

from __future__ import annotations

import os
from dataclasses import dataclass, field, fields, replace


@dataclass(frozen=True)
class Economics:
    """What an offer costs and what a kept customer is worth, in pounds."""

    discount_per_month: float = 3.0
    discount_months: int = 12
    contact_cost: float = 2.5
    network_cost_per_month: float = 17.0
    value_months: int = 24  # how long a customer who stays now is expected to stay

    def __post_init__(self) -> None:
        for f in fields(self):
            if getattr(self, f.name) < 0:
                raise ValueError(f"{f.name} cannot be negative")

    @property
    def discount_total(self) -> float:
        return self.discount_per_month * self.discount_months


@dataclass(frozen=True)
class Settings:
    customers: int = 80_000
    seed: int = 20261215
    folds: int = 5
    validation_share: float = 0.2
    test_share: float = 0.3
    bootstrap_rounds: int = 500
    economics: Economics = field(default_factory=Economics)

    def __post_init__(self) -> None:
        if self.customers < 1_000:
            raise ValueError("at least 1,000 customers are needed for a meaningful split")
        if not 0 < self.validation_share + self.test_share < 1:
            raise ValueError("validation and test shares must leave something to train on")
        if self.folds < 2:
            raise ValueError("cross-fitting needs at least two folds")

    @classmethod
    def from_env(cls, **overrides: object) -> Settings:
        """Defaults, then UPLIFT_* environment variables, then explicit arguments."""
        settings = cls()
        for name, kind in (("customers", int), ("seed", int), ("bootstrap_rounds", int)):
            raw = os.environ.get(f"UPLIFT_{name.upper()}")
            if raw is not None:
                try:
                    settings = replace(settings, **{name: kind(raw)})
                except ValueError as error:
                    raise ValueError(f"UPLIFT_{name.upper()}={raw!r}: {error}") from error
        given = {k: v for k, v in overrides.items() if v is not None}
        return replace(settings, **given) if given else settings
