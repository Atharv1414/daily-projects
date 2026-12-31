"""Seeded synthetic data for a fictional five-site car dealer group.

Everything here is invented: the group, the sites' figures, the vehicle makes and the people.
Patterns are planted on purpose so the BI layer has something real to find:

* Harrogate turns used stock slowly, so more of it passes 90 days and loses margin to price cuts.
* York sells finance on about half its cars, Wakefield on under a third.
* Halifax technicians take longer than the time sold on each job (low efficiency).
* New-car sales spike in March and September, the UK number-plate change months.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

YEAR = 2026
STOCK_START = pd.Timestamp("2025-10-01")
YEAR_START = pd.Timestamp(f"{YEAR}-01-01")
YEAR_END = pd.Timestamp(f"{YEAR}-12-31")

SITES = pd.DataFrame(
    {
        "site_id": [1, 2, 3, 4, 5],
        "site_name": ["Leeds", "York", "Harrogate", "Wakefield", "Halifax"],
        "area": ["West", "North", "North", "West", "West"],
        "monthly_overheads": [158_000, 142_000, 136_000, 128_000, 131_000],
    }
)

# Per-site behaviour: mean used days in stock, finance penetration, technician efficiency.
SITE_PROFILE = {
    1: {"used_days": 38, "finance": 0.42, "efficiency": 1.06, "used_intake": 62, "new_base": 34},
    2: {"used_days": 36, "finance": 0.52, "efficiency": 1.04, "used_intake": 55, "new_base": 30},
    3: {"used_days": 61, "finance": 0.40, "efficiency": 1.03, "used_intake": 52, "new_base": 26},
    4: {"used_days": 40, "finance": 0.29, "efficiency": 1.02, "used_intake": 48, "new_base": 24},
    5: {"used_days": 42, "finance": 0.41, "efficiency": 0.86, "used_intake": 46, "new_base": 22},
}

MAKES = {"new": ["Aurex"], "used": ["Aurex", "Corvane", "Helmsby", "Torvik", "Quillon"]}
SEGMENTS = ["Hatchback", "Saloon", "Estate", "SUV", "Electric"]
SEGMENT_PRICE = {"Hatchback": 14_500, "Saloon": 18_000, "Estate": 19_500, "SUV": 24_000, "Electric": 26_500}
PLATE_MONTH_UPLIFT = {3: 2.1, 9: 1.8}
PRICE_CUT_DAYS = (45, 60, 75, 90)
PRICE_CUT_RATE = 0.03
LABOUR_RATE = 150.0
WARRANTY_RATE = 120.0
TECH_COST_PER_HOUR = 30.0
TECHS_PER_SITE = 6


@dataclass(frozen=True)
class DealerData:
    """All raw tables produced by :func:`generate`."""

    sites: pd.DataFrame
    vehicles: pd.DataFrame
    technicians: pd.DataFrame
    workshop_jobs: pd.DataFrame
    attendance: pd.DataFrame
    targets: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        """Return the tables keyed by the warehouse table they load into."""
        return {
            "dim_site": self.sites,
            "fact_vehicle_stock": self.vehicles,
            "dim_technician": self.technicians,
            "fact_workshop_job": self.workshop_jobs,
            "fact_tech_attendance": self.attendance,
            "fact_unit_target": self.targets,
        }


def list_price_on(list_price: float, days_in_stock: int) -> float:
    """List price after the group's price-cut policy: 3% off at 45, 60, 75 and 90 days."""
    cuts = sum(1 for d in PRICE_CUT_DAYS if days_in_stock >= d)
    return round(list_price * (1 - PRICE_CUT_RATE) ** cuts, 2)


def _used_vehicles(rng: np.random.Generator, site_id: int, start_id: int) -> pd.DataFrame:
    prof = SITE_PROFILE[site_id]
    months = pd.period_range(STOCK_START, YEAR_END, freq="M")
    rows = []
    vid = start_id
    for month in months:
        n = rng.poisson(prof["used_intake"])
        days_in_month = month.days_in_month
        for _ in range(n):
            stock_in = month.start_time + pd.Timedelta(days=int(rng.integers(0, days_in_month)))
            segment = SEGMENTS[int(rng.choice(5, p=[0.3, 0.15, 0.12, 0.3, 0.13]))]
            list_price = round(SEGMENT_PRICE[segment] * rng.lognormal(0, 0.25), -1)
            purchase_cost = round(list_price * rng.uniform(0.82, 0.87), 2)
            prep_cost = round(rng.gamma(4, 110), 2)
            days = int(np.ceil(rng.gamma(2.0, prof["used_days"] / 2.0)))
            sold = stock_in + pd.Timedelta(days=days)
            row = {
                "vehicle_id": vid,
                "site_id": site_id,
                "stock_type": "used",
                "make": str(rng.choice(MAKES["used"])),
                "segment": segment,
                "stock_in_date": stock_in.date(),
                "list_price": list_price,
                "purchase_cost": purchase_cost,
                "prep_cost": prep_cost,
            }
            row.update(_sale_fields(rng, prof, sold, list_price, days))
            rows.append(row)
            vid += 1
    return pd.DataFrame(rows)


def _new_vehicles(rng: np.random.Generator, site_id: int, start_id: int) -> pd.DataFrame:
    prof = SITE_PROFILE[site_id]
    rows = []
    vid = start_id
    for month in pd.period_range(YEAR_START, YEAR_END, freq="M"):
        n = rng.poisson(prof["new_base"] * PLATE_MONTH_UPLIFT.get(month.month, 1.0))
        for _ in range(n):
            sold = month.start_time + pd.Timedelta(days=int(rng.integers(0, month.days_in_month)))
            days = int(rng.integers(5, 40))
            segment = SEGMENTS[int(rng.choice(5, p=[0.3, 0.1, 0.1, 0.3, 0.2]))]
            list_price = round(SEGMENT_PRICE[segment] * 1.45 * rng.lognormal(0, 0.12), -1)
            row = {
                "vehicle_id": vid,
                "site_id": site_id,
                "stock_type": "new",
                "make": "Aurex",
                "segment": segment,
                "stock_in_date": (sold - pd.Timedelta(days=days)).date(),
                "list_price": list_price,
                "purchase_cost": round(list_price * rng.uniform(0.90, 0.93), 2),
                "prep_cost": round(rng.gamma(3, 60), 2),
            }
            row.update(_sale_fields(rng, prof, sold, list_price, days, new=True))
            rows.append(row)
            vid += 1
    return pd.DataFrame(rows)


def _sale_fields(
    rng: np.random.Generator, prof: dict, sold: pd.Timestamp, list_price: float, days: int, new: bool = False
) -> dict:
    if sold > YEAR_END:
        return {
            "sold_date": None,
            "sale_price": None,
            "finance_flag": None,
            "finance_commission": None,
            "addon_gross": None,
        }
    asking = list_price if new else list_price_on(list_price, days)
    finance = bool(rng.random() < prof["finance"])
    return {
        "sold_date": sold.date(),
        "sale_price": round(asking * (1 - rng.uniform(0.0, 0.025)), 2),
        "finance_flag": finance,
        "finance_commission": round(rng.uniform(550, 1_250), 2) if finance else 0.0,
        "addon_gross": round(rng.gamma(2, 95), 2) if rng.random() < 0.35 else 0.0,
    }


def _workshop(rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    techs, jobs, attendance = [], [], []
    tech_id = 1
    job_id = 1
    months = pd.period_range(YEAR_START, YEAR_END, freq="M")
    job_types = ["Service", "MOT", "Repair", "Warranty"]
    for site_id, prof in SITE_PROFILE.items():
        for t in range(TECHS_PER_SITE):
            grade = "Master" if t < 2 else ("Technician" if t < 5 else "Apprentice")
            eff_base = prof["efficiency"] * {"Master": 1.08, "Technician": 1.0, "Apprentice": 0.82}[grade]
            techs.append(
                {
                    "technician_id": tech_id,
                    "site_id": site_id,
                    "tech_code": f"T{site_id}{t + 1:02d}",
                    "grade": grade,
                }
            )
            for month in months:
                attended = round(float(rng.normal(150, 8)), 1)
                attendance.append(
                    {
                        "technician_id": tech_id,
                        "month_start": month.start_time.date(),
                        "hours_attended": attended,
                    }
                )
                target_clocked = attended * rng.uniform(0.80, 0.90)
                clocked_total = 0.0
                while clocked_total < target_clocked:
                    jt = job_types[int(rng.choice(4, p=[0.42, 0.2, 0.28, 0.1]))]
                    sold = {
                        "Service": rng.choice([1.0, 1.5, 2.0]),
                        "MOT": 0.75,
                        "Repair": round(float(rng.gamma(2.2, 1.0)) + 0.5, 1),
                        "Warranty": round(float(rng.gamma(2.0, 0.9)) + 0.5, 1),
                    }[jt]
                    clocked = round(float(sold / (eff_base * rng.lognormal(0, 0.12))), 2)
                    rate = WARRANTY_RATE if jt == "Warranty" else LABOUR_RATE
                    parts = {
                        "Service": rng.gamma(6, 15),
                        "MOT": 0.0 if rng.random() < 0.7 else rng.gamma(2, 20),
                        "Repair": rng.gamma(2, 120),
                        "Warranty": rng.gamma(2, 90),
                    }[jt]
                    day = month.start_time + pd.Timedelta(days=int(rng.integers(0, month.days_in_month)))
                    jobs.append(
                        {
                            "job_id": job_id,
                            "site_id": site_id,
                            "technician_id": tech_id,
                            "job_date": day.date(),
                            "job_type": jt,
                            "hours_sold": float(sold),
                            "hours_clocked": clocked,
                            "labour_sales": round(float(sold) * rate, 2),
                            "parts_sales": round(float(parts), 2),
                            "parts_cost": round(float(parts) * rng.uniform(0.66, 0.74), 2),
                        }
                    )
                    clocked_total += clocked
                    job_id += 1
            tech_id += 1
    return pd.DataFrame(techs), pd.DataFrame(jobs), pd.DataFrame(attendance)


def _targets(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for site_id, prof in SITE_PROFILE.items():
        for month in pd.period_range(YEAR_START, YEAR_END, freq="M"):
            new = prof["new_base"] * PLATE_MONTH_UPLIFT.get(month.month, 1.0) * 1.05
            used = prof["used_intake"] * 1.02
            rows.append(
                {
                    "site_id": site_id,
                    "month_start": month.start_time.date(),
                    "stock_type": "new",
                    "unit_target": int(round(new)),
                }
            )
            rows.append(
                {
                    "site_id": site_id,
                    "month_start": month.start_time.date(),
                    "stock_type": "used",
                    "unit_target": int(round(used)),
                }
            )
    return pd.DataFrame(rows)


def generate(seed: int = 42) -> DealerData:
    """Generate the full dataset. The same seed always gives the same tables."""
    rng = np.random.default_rng(seed)
    frames = []
    next_id = 100_001
    for site_id in SITE_PROFILE:
        for build in (_used_vehicles, _new_vehicles):
            df = build(rng, site_id, next_id)
            next_id += len(df)
            frames.append(df)
    vehicles = pd.concat(frames, ignore_index=True)
    vehicles["registration_ref"] = [f"NV{v:06d}" for v in vehicles["vehicle_id"]]
    techs, jobs, attendance = _workshop(rng)
    return DealerData(SITES.copy(), vehicles, techs, jobs, attendance, _targets(rng))
