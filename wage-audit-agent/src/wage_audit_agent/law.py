"""The minimum wage sums. Plain code, tested against worked examples. The model never does these.

Rates and the arrears rule are from GOV.UK. All money is in whole pence and time in whole minutes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

ADULT, EIGHTEEN, YOUNG, APPRENTICE = "21 and over", "18 to 20", "under 18", "apprentice"

RATES: tuple[tuple[date, dict[str, int]], ...] = (
    (date(2025, 4, 1), {ADULT: 1221, EIGHTEEN: 1000, YOUNG: 755, APPRENTICE: 755}),
    (date(2026, 4, 1), {ADULT: 1271, EIGHTEEN: 1085, YOUNG: 800, APPRENTICE: 800}),
)


def rates_on(day: date) -> dict[str, int]:
    found = None
    for start, rates in RATES:
        if start <= day:
            found = rates
    if found is None:
        raise ValueError(f"no rates are held for {day}")
    return found


def age_on(born: date, day: date) -> int:
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def band(born: date, apprentice_since: date | None, day: date) -> str:
    """Which rate applies. The apprentice rate lasts until 19, or for the first year if later."""
    age = age_on(born, day)
    if apprentice_since and apprentice_since <= day:
        first_year = age_on(apprentice_since, day) < 1  # whole years since the start
        if age < 19 or first_year:
            return APPRENTICE
    if age >= 21:
        return ADULT
    return EIGHTEEN if age >= 18 else YOUNG


@dataclass(frozen=True)
class Shift:
    day: date
    site: str
    clock_in: int  # minutes after midnight
    clock_out: int
    unpaid_break: int
    travel_after: int  # minutes to the next site the same day; the journey home is 0


@dataclass(frozen=True)
class Payslip:
    paid_minutes: int
    rate: int
    overtime_premium: int  # only the part above the basic rate
    deductions: dict[str, int]  # taken for the employer's benefit, such as uniform

    @property
    def gross(self) -> int:
        return round(self.paid_minutes * self.rate / 60) + self.overtime_premium


@dataclass(frozen=True)
class Check:
    band: str
    required_rate: int
    worked_minutes: int
    travel_minutes: int
    counted_pay: int
    required_pay: int
    shortfall: int
    arrears: int


def check(
    born: date,
    apprentice_since: date | None,
    month_start: date,
    shifts: list[Shift],
    payslip: Payslip,
    today: date,
) -> Check:
    """One worker, one monthly pay period.

    * A new rate or a birthday counts from the first pay period that starts on or after it.
    * Travel between jobs is working time. Unpaid breaks and the journey home are not.
    * An overtime premium doesn't count towards the minimum wage. Uniform charges reduce what does.
    * Arrears are repaid at today's rate for the band the worker was in.
    """
    applies = band(born, apprentice_since, month_start)
    rate = rates_on(month_start)[applies]
    worked = sum(s.clock_out - s.clock_in - s.unpaid_break for s in shifts)
    travel = sum(s.travel_after for s in shifts)
    counted = payslip.gross - payslip.overtime_premium - sum(payslip.deductions.values())
    # Rounded the same way as a payslip, or exact pay would look a penny short.
    required = round((worked + travel) * rate / 60)
    shortfall = max(0, required - counted)
    now = rates_on(today)[applies]
    arrears = -(-shortfall * max(rate, now) // rate)
    return Check(applies, rate, worked, travel, counted, required, shortfall, arrears)
