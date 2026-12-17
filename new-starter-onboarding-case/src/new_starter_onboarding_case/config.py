"""Assumptions in one place. Every number the business case rests on is named here, with
where it comes from, so a reviewer can challenge it and the sensitivity analysis can vary it."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date

COMPANY = "Brindle Facilities Group"
DATA_START = date(2025, 1, 6)
DATA_END = date(2026, 11, 30)
TARGET_DAYS = 14  # HR's own service standard: offer accepted to first day
SEED = 2026

ROLES: dict[str, dict] = {
    # share of hires, needs DBS (probability), needs SIA, needs IT, billable, 90-day attrition base
    "Cleaning operative": {
        "share": 0.45,
        "dbs": 0.40,
        "sia": False,
        "it": False,
        "billable": True,
        "attrition": 0.22,
        "replace_cost": 2_400,
    },
    "Security officer": {
        "share": 0.25,
        "dbs": 1.0,
        "sia": True,
        "it": False,
        "billable": True,
        "attrition": 0.17,
        "replace_cost": 3_100,
    },
    "Mobile engineer": {
        "share": 0.12,
        "dbs": 0.30,
        "sia": False,
        "it": True,
        "billable": True,
        "attrition": 0.09,
        "replace_cost": 6_800,
    },
    "Site supervisor": {
        "share": 0.08,
        "dbs": 1.0,
        "sia": False,
        "it": True,
        "billable": True,
        "attrition": 0.08,
        "replace_cost": 5_200,
    },
    "Office and support": {
        "share": 0.10,
        "dbs": 0.0,
        "sia": False,
        "it": True,
        "billable": False,
        "attrition": 0.07,
        "replace_cost": 4_300,
    },
}
REGIONS = ["London", "South East", "Midlands", "North West", "Yorkshire", "Scotland"]


@dataclass(frozen=True)
class Finance:
    """Inputs to the financial model, at 2027 prices."""

    discount_rate: float = 0.08  # the group's hurdle rate for internal projects
    years: int = 5
    hires_per_year: int = 1_650  # last twelve months of the event log, rounded
    # Benefits
    rerecruit_cost: float = 1_150.0  # advert, screening, interview time per withdrawal
    billable_day_value: float = 165.0  # contribution margin of one billed operative day
    hr_admin_hour_cost: float = 19.5  # loaded cost of an HR administrator hour
    hr_minutes_saved_per_hire: float = 95.0  # chasing, re-keying, booking RTW appointments
    benefit_realisation: float = 1.0  # share of modelled benefit actually captured
    ramp: tuple[float, ...] = (0.5, 0.9, 1.0, 1.0, 1.0)  # adoption by year
    # Costs
    implementation: float = 145_000.0  # platform configuration, HRIS and payroll integration
    change_and_training: float = 42_000.0
    internal_team: float = 64_000.0  # project manager and analyst, year 0
    licence_per_year: float = 38_000.0
    idvt_per_check: float = 3.40  # digital right-to-work check (IDSP), per hire
    support_per_year: float = 12_000.0


@dataclass(frozen=True)
class Settings:
    seed: int = SEED
    hires: int = 3_300
    finance: Finance = field(default_factory=Finance)

    def with_finance(self, **changes) -> Settings:
        return replace(self, finance=replace(self.finance, **changes))
