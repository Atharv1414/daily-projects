"""Seeded synthetic HR data for Calderbrook Group, an invented UK employer of about 2,000.

Produces the raw extracts a real HRIS, payroll and applicant-tracking system would hand
over, messiness included:

* an append-only HR event log (hires, pay changes, promotions, transfers, hours changes,
  family leave, leavers) with duplicated events and back-dated corrections;
* monthly payroll lines with basic pay, allowances, overtime and bonuses, and months of
  reduced pay during long leave;
* recruitment requisitions and applications with stage timestamps;
* the organisation hierarchy and grade structure.

The pay structure is built so that, as in many UK employers, women are over-represented
in part-time and lower-graded roles: that, not unequal pay for equal work, is what
produces most of the gap the BI layer measures.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

START = date(2022, 1, 1)
END = date(2026, 11, 30)
FULL_TIME_HOURS = 37.5

DIVISIONS = {
    # name: (departments, share of hires, female share, part-time propensity, grade weights G1..G9)
    "Retail Operations": (
        ["Stores North", "Stores South", "Stores Scotland", "Online Fulfilment"],
        0.36,
        0.64,
        0.45,
        [30, 26, 18, 10, 7, 5, 2, 1.2, 0.8],
    ),
    "Distribution": (
        ["Calder Park DC", "Leeds DC", "Transport"],
        0.24,
        0.24,
        0.10,
        [24, 28, 20, 12, 8, 5, 2, 0.6, 0.4],
    ),
    "Customer Service": (
        ["Contact Centre", "Complaints & Resolution"],
        0.14,
        0.70,
        0.35,
        [20, 30, 25, 12, 7, 4, 1.4, 0.4, 0.2],
    ),
    "Technology": (
        ["Engineering", "Data & Analytics", "IT Operations"],
        0.12,
        0.27,
        0.05,
        [0, 2, 6, 14, 24, 26, 16, 8, 4],
    ),
    "Corporate Services": (
        ["Finance", "People", "Legal & Risk", "Executive Office"],
        0.14,
        0.58,
        0.22,
        [0, 6, 14, 20, 20, 16, 12, 8, 4],
    ),
}

GRADES = [  # grade, salary min, salary max (FTE, £), bonus target %
    ("G1", 24_000, 25_500, 0.0),
    ("G2", 25_500, 28_000, 0.0),
    ("G3", 28_000, 32_500, 0.02),
    ("G4", 32_500, 39_000, 0.03),
    ("G5", 39_000, 48_000, 0.05),
    ("G6", 48_000, 60_000, 0.08),
    ("G7", 60_000, 78_000, 0.10),
    ("G8", 78_000, 100_000, 0.15),
    ("G9", 100_000, 150_000, 0.25),
]
GRADE_INDEX = {g[0]: i for i, g in enumerate(GRADES)}

SOURCES = ["Careers site", "Job board", "Referral", "Agency", "LinkedIn"]
LEAVE_REASONS = [
    "Resignation",
    "Resignation",
    "Resignation",
    "Dismissal",
    "Redundancy",
    "Retirement",
    "End of fixed term",
]
VOLUNTARY = {"Resignation", "Retirement"}


@dataclass
class Generated:
    org_units: pd.DataFrame
    grades: pd.DataFrame
    employees: pd.DataFrame
    events: pd.DataFrame
    payroll: pd.DataFrame
    requisitions: pd.DataFrame
    applications: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        return {
            "org_units": self.org_units,
            "grades": self.grades,
            "employees": self.employees,
            "events": self.events,
            "payroll": self.payroll,
            "requisitions": self.requisitions,
            "applications": self.applications,
        }


def month_starts(start: date = START, end: date = END) -> list[date]:
    months = []
    d = date(start.year, start.month, 1)
    while d <= end:
        months.append(d)
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return months


def month_end(d: date) -> date:
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return nxt - timedelta(days=1)


class _Builder:
    def __init__(self, seed: int, scale: float) -> None:
        self.rng = np.random.default_rng(seed)
        self.scale = scale
        self.events: list[dict] = []
        self.event_id = 0
        self.people: dict[int, dict] = {}

    # ---- organisation ------------------------------------------------------------------

    def org(self) -> pd.DataFrame:
        rows = [{"unit_id": "U000", "parent_id": None, "name": "Calderbrook Group", "level": 0}]
        n = 1
        self.teams: dict[str, list[str]] = {}
        for division, (departments, *_) in DIVISIONS.items():
            div_id = f"U{n:03d}"
            n += 1
            rows.append({"unit_id": div_id, "parent_id": "U000", "name": division, "level": 1})
            self.teams[division] = []
            for dept in departments:
                dept_id = f"U{n:03d}"
                n += 1
                rows.append({"unit_id": dept_id, "parent_id": div_id, "name": dept, "level": 2})
                for t in range(int(self.rng.integers(2, 5))):
                    team_id = f"U{n:03d}"
                    n += 1
                    rows.append(
                        {
                            "unit_id": team_id,
                            "parent_id": dept_id,
                            "name": f"{dept} team {chr(65 + t)}",
                            "level": 3,
                        }
                    )
                    self.teams[division].append(team_id)
        return pd.DataFrame(rows)

    # ---- people ------------------------------------------------------------------------

    def emit(self, emp: int, kind: str, when: date, **payload) -> None:
        self.event_id += 1
        lag = int(self.rng.choice([0, 0, 0, 1, 2, 5, 14]))
        self.events.append(
            {
                "event_id": self.event_id,
                "employee_id": emp,
                "event_type": kind,
                "effective_date": when,
                "recorded_at": pd.Timestamp(when + timedelta(days=lag)),
                "unit_id": payload.get("unit_id"),
                "grade": payload.get("grade"),
                "annual_salary": payload.get("annual_salary"),
                "fte": payload.get("fte"),
                "leave_reason": payload.get("leave_reason"),
                "requisition_id": payload.get("req"),
            }
        )

    def salary(self, grade: str, gender: str, tenure_years: float) -> int:
        lo, hi = GRADES[GRADE_INDEX[grade]][1:3]
        position = min(1.0, max(0.0, self.rng.beta(2, 3) + tenure_years * 0.03))
        # A small residual within-grade difference (negotiated starting salaries).
        position *= 0.97 if gender == "F" else 1.0
        return int(round((lo + (hi - lo) * position) / 50) * 50)

    def new_person(self, emp: int, division: str, hire: date, req: str | None = None) -> None:
        _, share_hires, female, part_time, weights = DIVISIONS[division]
        rng = self.rng
        roll = rng.random()
        gender = "F" if roll < female * 0.985 else ("X" if roll < female * 0.985 + 0.012 else "M")
        w = np.array(weights, dtype=float)
        if gender == "F":  # mild vertical segregation within each division
            w = w * np.linspace(1.12, 0.7, len(w))
        grade = GRADES[int(rng.choice(len(GRADES), p=w / w.sum()))][0]
        pt_prob = part_time * (1.6 if gender == "F" else 0.6) * (1.0 if grade <= "G4" else 0.4)
        fte = 1.0 if rng.random() > pt_prob else float(rng.choice([0.4, 0.5, 0.6, 0.8]))
        unit = str(rng.choice(self.teams[division]))
        birth = hire - timedelta(days=int(rng.integers(18 * 365, 60 * 365)))
        self.people[emp] = {
            "employee_id": emp,
            "gender": gender,
            "birth_date": birth,
            "division": division,
            "grade": grade,
            "fte": fte,
            "unit": unit,
            "hired": hire,
            "salary": self.salary(grade, gender, 0),
            "left": None,
            "leave": None,
        }
        self.emit(
            emp,
            "HIRE",
            hire,
            unit_id=unit,
            grade=grade,
            annual_salary=self.people[emp]["salary"],
            fte=fte,
            req=req,
        )

    def build_people(self) -> None:
        rng = self.rng
        emp = 100_000
        opening = int(1_900 * self.scale)
        shares = np.array([d[1] for d in DIVISIONS.values()])
        names = list(DIVISIONS)
        for _ in range(opening):
            emp += 1
            hire = START - timedelta(days=int(rng.exponential(5 * 365)))
            self.new_person(emp, str(rng.choice(names, p=shares / shares.sum())), hire)
        self.next_emp = emp
        self.shares = shares
        self.names = names

    # ---- month by month life -----------------------------------------------------------

    def simulate(self, requisitions: pd.DataFrame) -> None:
        rng = self.rng
        reqs_by_month: dict[date, list[dict]] = {}
        for r in requisitions.to_dict("records"):
            if r["filled_on"] is not None:
                key = date(r["filled_on"].year, r["filled_on"].month, 1)
                reqs_by_month.setdefault(key, []).append(r)
        annual_turnover = {
            "Retail Operations": 0.27,
            "Distribution": 0.2,
            "Customer Service": 0.3,
            "Technology": 0.12,
            "Corporate Services": 0.13,
        }
        for m in month_starts():
            active = [p for p in self.people.values() if p["left"] is None and p["hired"] <= m]
            # Annual pay review each April: 3-5%, plus promotions.
            if m.month == 4:
                for p in active:
                    rise = rng.uniform(0.03, 0.05)
                    if rng.random() < 0.08 and p["grade"] != "G9":
                        p["grade"] = GRADES[GRADE_INDEX[p["grade"]] + 1][0]
                        lo = GRADES[GRADE_INDEX[p["grade"]]][1]
                        p["salary"] = max(int(p["salary"] * (1 + rise + 0.06)), lo)
                        self.emit(
                            p["employee_id"],
                            "PROMOTION",
                            m,
                            grade=p["grade"],
                            annual_salary=p["salary"],
                        )
                    else:
                        p["salary"] = int(round(p["salary"] * (1 + rise) / 50) * 50)
                        self.emit(p["employee_id"], "PAY_CHANGE", m, annual_salary=p["salary"])
            for p in active:
                day = m + timedelta(days=int(rng.integers(0, 27)))
                if p["leave"] is not None:
                    if day >= p["leave"]:
                        self.emit(p["employee_id"], "LEAVE_END", day)
                        p["leave"] = None
                    continue
                monthly_quit = 1 - (1 - annual_turnover[p["division"]]) ** (1 / 12)
                tenure = (m - p["hired"]).days / 365
                if tenure < 1:
                    monthly_quit *= 1.6  # new starters leave more often
                if rng.random() < monthly_quit:
                    reason = str(rng.choice(LEAVE_REASONS))
                    p["left"] = day
                    self.emit(p["employee_id"], "TERMINATION", day, leave_reason=reason)
                    continue
                if rng.random() < 0.004:
                    self.emit(
                        p["employee_id"],
                        "TRANSFER",
                        day,
                        unit_id=str(rng.choice(self.teams[p["division"]])),
                    )
                if rng.random() < 0.003:
                    p["fte"] = 1.0 if p["fte"] < 1 else 0.6
                    self.emit(p["employee_id"], "FTE_CHANGE", day, fte=p["fte"])
                # Family or long-term sick leave: some months on reduced pay.
                if rng.random() < (0.006 if p["gender"] == "F" else 0.002):
                    p["leave"] = day + timedelta(days=int(rng.integers(90, 330)))
                    self.emit(p["employee_id"], "LEAVE_START", day)
            for r in reqs_by_month.get(m, []):
                self.next_emp += 1
                self.new_person(
                    self.next_emp, r["division"], r["filled_on"], req=r["requisition_id"]
                )

    # ---- payroll -----------------------------------------------------------------------

    def payroll(self, events: pd.DataFrame) -> pd.DataFrame:
        """Monthly pay from each person's state at mid-month (computed from clean events)."""
        rng = self.rng
        rows = []
        ev = events.sort_values(["employee_id", "effective_date", "recorded_at"])
        grouped = {k: g.to_dict("records") for k, g in ev.groupby("employee_id")}
        months = month_starts()
        for emp, items in grouped.items():
            person = self.people[emp]
            s: dict = {}
            idx = 0
            for m in months:
                me = month_end(m)
                while idx < len(items) and items[idx]["effective_date"] <= me:
                    e = items[idx]
                    for k in ("unit_id", "grade", "annual_salary", "fte"):
                        if e[k] is not None and not pd.isna(e[k]):
                            s[k] = e[k]
                    if e["event_type"] == "HIRE":
                        s["hired"] = e["effective_date"]
                    if e["event_type"] == "TERMINATION":
                        s["left"] = e["effective_date"]
                    if e["event_type"] == "LEAVE_START":
                        s["leave_from"] = e["effective_date"]
                    if e["event_type"] == "LEAVE_END":
                        s.pop("leave_from", None)
                    idx += 1
                if "hired" not in s or s["hired"] > me:
                    continue
                if "left" in s and s["left"] < m:
                    break
                days = (me - m).days + 1
                first = max(m, s["hired"])
                last = min(me, s.get("left", me))
                share = ((last - first).days + 1) / days
                fte = float(s["fte"])
                basic = s["annual_salary"] / 12 * fte * share
                reduced = "leave_from" in s and (me - s["leave_from"]).days > 42
                if reduced:
                    basic *= 0.35  # statutory-level pay after six weeks
                division = person["division"]
                shift = (
                    basic * 0.08
                    if division in ("Distribution", "Retail Operations")
                    and GRADE_INDEX[s["grade"]] <= 3
                    and rng.random() < 0.5
                    else 0.0
                )
                overtime = (
                    basic * rng.uniform(0.02, 0.12)
                    if division == "Distribution" and person["gender"] != "F" and rng.random() < 0.4
                    else (basic * rng.uniform(0.01, 0.06) if rng.random() < 0.08 else 0.0)
                )
                bonus = 0.0
                if m.month == 3 and not reduced:
                    target = GRADES[GRADE_INDEX[s["grade"]]][3]
                    if target > 0:
                        bonus = s["annual_salary"] * fte * target * rng.uniform(0.6, 1.4)
                    elif rng.random() < 0.25:
                        bonus = 250.0  # store performance voucher, paid as bonus
                rows.append(
                    {
                        "employee_id": emp,
                        "pay_period": m,
                        "period_days": days,
                        "days_employed": (last - first).days + 1,
                        "unit_id": s["unit_id"],
                        "grade": s["grade"],
                        "contract_hours": round(FULL_TIME_HOURS * fte, 2),
                        "basic_pay": round(basic, 2),
                        "allowances": round(shift, 2),
                        "overtime_pay": round(overtime, 2),
                        "bonus_pay": round(bonus, 2),
                        "reduced_pay_leave": bool(reduced),
                    }
                )
        return pd.DataFrame(rows)


def _requisitions(
    rng: np.random.Generator, teams: dict[str, list[str]], scale: float
) -> tuple[pd.DataFrame, pd.DataFrame]:
    reqs = []
    apps = []
    rid = 0
    aid = 0
    shares = np.array([d[1] for d in DIVISIONS.values()])
    names = list(DIVISIONS)
    for m in month_starts():
        for _ in range(int(rng.poisson(44 * scale))):
            rid += 1
            division = str(rng.choice(names, p=shares / shares.sum()))
            opened = m + timedelta(days=int(rng.integers(0, 27)))
            req_id = f"R{rid:05d}"
            n_apps = int(rng.poisson(9 if division == "Technology" else 16)) + 2
            hired_at = None
            female = DIVISIONS[division][2]
            for _a in range(n_apps):
                aid += 1
                source = str(rng.choice(SOURCES, p=[0.34, 0.3, 0.12, 0.14, 0.1]))
                applied = opened + timedelta(days=int(rng.integers(0, 21)))
                stages = {"applied_at": applied}
                quality = rng.random() + (0.15 if source == "Referral" else 0.0)
                t = applied
                for stage, pass_rate, lag in (
                    ("screened_at", 0.55, 4),
                    ("interviewed_at", 0.45, 8),
                    ("offered_at", 0.3, 6),
                ):
                    if (
                        quality < 1 - pass_rate * (1.3 if stage == "screened_at" else 1.0)
                        or hired_at is not None
                    ):
                        break
                    t = t + timedelta(days=int(rng.integers(1, lag * 2)))
                    stages[stage] = t
                    quality = rng.random() + (0.15 if source == "Referral" else 0.0)
                if "offered_at" in stages and hired_at is None and rng.random() < 0.8:
                    stages["accepted_at"] = stages["offered_at"] + timedelta(
                        days=int(rng.integers(1, 6))
                    )
                    start = stages["accepted_at"] + timedelta(days=int(rng.integers(14, 45)))
                    if start <= END:
                        stages["started_at"] = start
                        hired_at = start
                withdrawn = "accepted_at" not in stages and rng.random() < 0.12
                apps.append(
                    {
                        "application_id": f"A{aid:06d}",
                        "requisition_id": req_id,
                        "candidate_gender": "F" if rng.random() < female else "M",
                        "source": source,
                        "withdrew": bool(withdrawn),
                        **stages,
                    }
                )
            reqs.append(
                {
                    "requisition_id": req_id,
                    "division": division,
                    "unit_id": str(rng.choice(teams[division])),
                    "opened_on": opened,
                    "filled_on": hired_at,
                }
            )
    return pd.DataFrame(reqs), pd.DataFrame(apps)


def generate(seed: int = 7, scale: float = 1.0) -> Generated:
    """Builds every raw table. scale=1.0 gives ~2,000 staff and ~120k payroll lines."""
    b = _Builder(seed, scale)
    org = b.org()
    b.build_people()
    requisitions, applications = _requisitions(b.rng, b.teams, scale)
    b.simulate(requisitions)
    events = pd.DataFrame(b.events)
    payroll = b.payroll(events)

    # Messiness, as delivered by the HRIS extract:
    rng = b.rng
    dupes = events.sample(frac=0.01, random_state=seed).copy()
    dupes["event_id"] = np.arange(len(events) + 1, len(events) + 1 + len(dupes))
    dupes["recorded_at"] = dupes["recorded_at"] + pd.Timedelta(hours=1)
    # Back-dated corrections: a wrong salary keyed in, then corrected later for the same date.
    pay = events[events["event_type"] == "PAY_CHANGE"].sample(frac=0.03, random_state=seed + 1)
    wrong = pay.copy()
    wrong["annual_salary"] = (wrong["annual_salary"] * 10).astype("Int64")  # an extra zero
    wrong["recorded_at"] = wrong["recorded_at"] - pd.Timedelta(days=3)
    wrong["event_id"] = np.arange(
        len(events) + len(dupes) + 1, len(events) + len(dupes) + 1 + len(wrong)
    )
    events = pd.concat([events, dupes, wrong], ignore_index=True)
    events = events.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    events["annual_salary"] = events["annual_salary"].astype("Int64")

    employees = pd.DataFrame(
        [
            {
                "employee_id": p["employee_id"],
                "gender": None if p["gender"] == "X" and rng.random() < 0.5 else p["gender"],
                "birth_date": p["birth_date"],
            }
            for p in b.people.values()
        ]
    )
    grades = pd.DataFrame(
        [
            {"grade": g, "salary_min": lo, "salary_max": hi, "bonus_target": t}
            for g, lo, hi, t in GRADES
        ]
    )
    return Generated(org, grades, employees, events, payroll, requisitions, applications)
