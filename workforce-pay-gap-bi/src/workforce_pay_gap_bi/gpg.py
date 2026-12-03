"""An independent pandas implementation of the statutory gender pay gap figures.

It works from the raw extracts only (no SQL layer), so agreement with mart_gpg_* is real
evidence that the warehouse is right. Used by the validation suite and the tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from .generator import Generated


@dataclass(frozen=True)
class GapResult:
    report_year: int
    full_pay_relevant: int
    mean_gap_pct: float
    median_gap_pct: float
    bonus_mean_gap_pct: float
    bonus_median_gap_pct: float
    pct_male_bonus: float
    pct_female_bonus: float
    quartile_pct_female: tuple[float, float, float, float]


def gap(male: float, female: float) -> float:
    """Percentage by which women's pay is lower than men's (negative: women paid more)."""
    if male == 0:
        raise ValueError("men's pay is zero: the gap is undefined")
    return round(100 * (male - female) / male, 1)


def quartile_sizes(n: int) -> list[int]:
    """Four groups as equal as possible; earlier groups take the remainder (like NTILE)."""
    base, extra = divmod(n, 4)
    return [base + (1 if i < extra else 0) for i in range(4)]


def employed_on(data: Generated, day: date) -> pd.Series:
    ev = data.events.drop_duplicates(["employee_id", "event_type", "effective_date"])
    hires = ev[ev.event_type == "HIRE"].groupby("employee_id").effective_date.min()
    leaves = ev[ev.event_type == "TERMINATION"].groupby("employee_id").effective_date.max()
    frame = pd.DataFrame({"hired": hires}).join(leaves.rename("left"))
    active = (frame.hired <= day) & (frame.left.isna() | (frame.left > day))
    return pd.Series(frame.index[active])


def interleave_ties(frame: pd.DataFrame) -> pd.DataFrame:
    """Orders by rate (to the penny), alternating genders inside a run of equal rates."""
    # Half-up to the penny, computed exactly as the SQL does (not Python's half-even round).
    frame = frame.assign(rate_pence=np.floor(frame.hourly_rate * 100 + 0.5).astype("int64"))
    frame = frame.sort_values(["rate_pence", "gender", "employee_id"])
    frame["tie_rank"] = frame.groupby(["rate_pence", "gender"]).cumcount()
    return frame.sort_values(["rate_pence", "tie_rank", "gender"]).reset_index(drop=True)


def compute(data: Generated, year: int) -> GapResult:
    snapshot = date(year, 4, 5)
    period = pd.Timestamp(year, 4, 1)
    people = data.employees.set_index("employee_id").gender
    relevant = employed_on(data, snapshot)
    relevant = relevant[relevant.map(people).isin(["F", "M"])]

    pay = data.payroll.copy()
    pay["pay_period"] = pd.to_datetime(pay.pay_period)
    april = pay[(pay.pay_period == period) & pay.employee_id.isin(relevant)]
    april = april[~april.reduced_pay_leave]
    hourly = (april.basic_pay + april.allowances) * 7 / april.days_employed / april.contract_hours
    full = pd.DataFrame({"employee_id": april.employee_id, "hourly_rate": hourly})
    full["gender"] = full.employee_id.map(people)
    men = full[full.gender == "M"].hourly_rate
    women = full[full.gender == "F"].hourly_rate

    window = pay[(pay.pay_period >= period - pd.DateOffset(months=12)) & (pay.pay_period < period)]
    bonus = window.groupby("employee_id").bonus_pay.sum().reindex(relevant, fill_value=0.0)
    bonus_gender = bonus.index.map(people)
    got = bonus[bonus > 0]
    got_gender = got.index.map(people)
    bm, bf = got[got_gender == "M"], got[got_gender == "F"]

    ordered = interleave_ties(full)
    shares = []
    start = 0
    for size in quartile_sizes(len(ordered)):
        chunk = ordered.iloc[start : start + size]
        shares.append(round(100 * float((chunk.gender == "F").mean()), 1))
        start += size

    return GapResult(
        report_year=year,
        full_pay_relevant=len(full),
        mean_gap_pct=gap(men.mean(), women.mean()),
        median_gap_pct=gap(float(np.median(men)), float(np.median(women))),
        bonus_mean_gap_pct=gap(bm.mean(), bf.mean()),
        bonus_median_gap_pct=gap(float(np.median(bm)), float(np.median(bf))),
        pct_male_bonus=round(100 * len(bm) / int((bonus_gender == "M").sum()), 1),
        pct_female_bonus=round(100 * len(bf) / int((bonus_gender == "F").sum()), 1),
        quartile_pct_female=tuple(shares),  # type: ignore[arg-type]
    )
