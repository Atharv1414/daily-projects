"""Seeded synthetic data for a fictional specialist hospital medicine sold in the UK.

Everything here is invented: the brand (Bronquara), the two competitor brands, every hospital account
and every number. The generator simulates a patient-flow model per account and month:

* each account has an eligible patient pool that grows slowly;
* the whole treatment class starts and stops patients every month;
* our brand wins a share of those new starts and loses a share of its active patients;
* units (packs) follow active patients; net sales are units x a contract net price per account.

Four commercial patterns are planted so the dashboard has something real to find (see docs/ARCHITECTURE.md).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

BRAND = "Bronquara"
COMPETITORS = ("Competitor A", "Competitor B")
LIST_PRICE_GBP = 1180.0

REGIONS: dict[str, str] = {
    "London": "England",
    "South East": "England",
    "South West": "England",
    "East of England": "England",
    "Midlands": "England",
    "North West": "England",
    "North East & Yorkshire": "England",
    "Scotland": "Scotland",
    "Wales": "Wales",
    "Northern Ireland": "Northern Ireland",
}

SEGMENTS = ("Specialist centre", "Teaching hospital", "District general")
SEGMENT_SUFFIX = {
    "Specialist centre": "Respiratory Institute",
    "Teaching hospital": "University Hospital",
    "District general": "General Hospital",
}
# Accounts per region by segment: one specialist centre, two teaching hospitals, three district generals.
SEGMENT_MIX = ("Specialist centre", "Teaching hospital", "Teaching hospital") + ("District general",) * 3

_PREFIXES = (
    "Brin", "Cass", "Dorr", "Elv", "Fald", "Gwen", "Hask", "Ilm", "Jor", "Kell",
    "Lorr", "Mab", "Nesh", "Orm", "Pell", "Quill", "Rask", "Sorr", "Tamb", "Vell",
)  # fmt: skip
_SUFFIXES = ("mere", "ford", "wick", "stead", "combe", "holt", "by", "thorpe", "leigh", "worth")

# Segment behaviour: eligible pool range, class treatment rate, class monthly start rate,
# our base share of new starts, field calls per month, contract discount.
_SEGMENT_PARAMS = {
    "Specialist centre": dict(elig=(520, 760), treat=0.55, start=0.0135, share=0.45, calls=14.0, disc=0.12),
    "Teaching hospital": dict(elig=(240, 400), treat=0.45, start=0.011, share=0.38, calls=9.0, disc=0.09),
    "District general": dict(elig=(90, 220), treat=0.30, start=0.0075, share=0.22, calls=3.0, disc=0.06),
}

CLASS_STOP_RATE = 0.020
BRAND_STOP_RATE = 0.018
TARGET_GROWTH = 0.12  # 2026 regional targets = 2025 actual units for the same month x 1.12

# Planted patterns.
COMPETITOR_LAUNCH_REGION = "London"
COMPETITOR_LAUNCH_MONTH = pd.Period("2026-04", "M")
OVERCALLED_REGION = "Midlands"
PROTOCOL_REGION = "North East & Yorkshire"
PROTOCOL_MONTH = pd.Period("2026-02", "M")
PERSISTENCE_REGION = "South West"
PERSISTENCE_MONTH = pd.Period("2026-06", "M")


@dataclass(frozen=True)
class SyntheticData:
    """The generated source extracts, one DataFrame per warehouse table."""

    months: pd.DataFrame
    regions: pd.DataFrame
    accounts: pd.DataFrame
    products: pd.DataFrame
    sales: pd.DataFrame
    market_units: pd.DataFrame
    patients: pd.DataFrame
    calls: pd.DataFrame
    targets: pd.DataFrame


def _account_names(rng: np.random.Generator, n: int) -> list[str]:
    combos = [p + s for p in _PREFIXES for s in _SUFFIXES]
    picked = rng.choice(len(combos), size=n, replace=False)
    return [combos[i] for i in picked]


def month_range(start: str = "2025-01", end: str = "2026-11") -> pd.PeriodIndex:
    """Monthly periods covered by the extract (inclusive)."""
    return pd.period_range(start, end, freq="M")


def generate(seed: int = 42, start: str = "2025-01", end: str = "2026-11") -> SyntheticData:
    """Generate the full synthetic dataset. The same seed always gives the same data."""
    rng = np.random.default_rng(seed)
    months = month_range(start, end)

    month_df = pd.DataFrame(
        {
            "month_key": [m.year * 100 + m.month for m in months],
            "month_start": [m.start_time.date() for m in months],
            "year": [m.year for m in months],
            "month": [m.month for m in months],
            "quarter": [m.quarter for m in months],
            "month_label": [m.strftime("%b %y") for m in months],
        }
    )
    region_df = pd.DataFrame(
        {
            "region_key": range(1, len(REGIONS) + 1),
            "region_name": list(REGIONS),
            "nation": list(REGIONS.values()),
        }
    )
    product_df = pd.DataFrame(
        {
            "product_key": [1, 2, 3],
            "product_name": [BRAND, *COMPETITORS],
            "is_own_brand": [True, False, False],
        }
    )

    n_accounts = len(REGIONS) * len(SEGMENT_MIX)
    places = _account_names(rng, n_accounts)
    accounts, sales, market, patients, calls = [], [], [], [], []
    key = 0
    protocol_done = False
    persistence_done = False
    for region_key, region in enumerate(REGIONS, start=1):
        for segment in SEGMENT_MIX:
            key += 1
            p = _SEGMENT_PARAMS[segment]
            name = f"{places[key - 1]} {SEGMENT_SUFFIX[segment]}"
            accounts.append(
                {
                    "account_key": key,
                    "account_code": f"HA{key:03d}",
                    "account_name": name,
                    "region_key": region_key,
                    "segment": segment,
                }
            )
            eligible = float(rng.uniform(*p["elig"]))
            class_active = eligible * p["treat"]
            share = p["share"] * rng.uniform(0.85, 1.15)
            if region == OVERCALLED_REGION:
                share *= 0.65
            own_active = class_active * share
            discount = p["disc"] + rng.uniform(-0.02, 0.02)
            call_rate = p["calls"] * (1.8 if region == OVERCALLED_REGION else 1.0)
            # The specialist centre in the protocol region adds the brand to its local treatment protocol
            # (more starts plus switches in); the one in the persistence region starts losing patients.
            protocol = region == PROTOCOL_REGION and segment == "Specialist centre" and not protocol_done
            protocol_done = protocol_done or protocol
            persistence = (
                region == PERSISTENCE_REGION and segment == "Specialist centre" and not persistence_done
            )
            persistence_done = persistence_done or persistence

            for m in months:
                mk = m.year * 100 + m.month
                eligible *= 1.004
                start_share = share
                stop_rate = BRAND_STOP_RATE
                if region == COMPETITOR_LAUNCH_REGION and m >= COMPETITOR_LAUNCH_MONTH:
                    start_share *= 0.55
                    stop_rate += 0.008
                if protocol and m >= PROTOCOL_MONTH:
                    start_share = 0.85
                if persistence and m >= PERSISTENCE_MONTH:
                    stop_rate = 0.065
                class_starts = int(rng.poisson(eligible * p["start"]))
                own_starts = int(rng.binomial(class_starts, min(start_share, 0.95)))
                if protocol and m >= PROTOCOL_MONTH:
                    own_starts += int(rng.poisson(3.0))  # patients switched in from competitor brands
                own_stops = int(rng.binomial(max(int(round(own_active)), 0), stop_rate))
                class_stops = int(rng.binomial(max(int(round(class_active)), 0), CLASS_STOP_RATE))
                own_active = max(own_active + own_starts - own_stops, 0.0)
                class_active = max(class_active + class_starts - class_stops, own_active)
                packs = rng.uniform(0.98, 1.04)
                own_units = int(round(own_active * packs))
                class_units = max(int(round(class_active * packs)), own_units)
                comp_a = int(round((class_units - own_units) * 0.6))
                comp_b = class_units - own_units - comp_a
                net_price = LIST_PRICE_GBP * (1 - discount)
                sales.append(
                    {
                        "month_key": mk,
                        "account_key": key,
                        "units": own_units,
                        "gross_sales": round(own_units * LIST_PRICE_GBP, 2),
                        "net_sales": round(own_units * net_price, 2),
                    }
                )
                for product_key, units in ((1, own_units), (2, comp_a), (3, comp_b)):
                    market.append(
                        {"month_key": mk, "account_key": key, "product_key": product_key, "units": units}
                    )
                patients.append(
                    {
                        "month_key": mk,
                        "account_key": key,
                        "new_starts": own_starts,
                        "stops": own_stops,
                        "active_patients": int(round(own_active)),
                        "eligible_patients": int(round(eligible)),
                    }
                )
                calls.append({"month_key": mk, "account_key": key, "calls": int(rng.poisson(call_rate))})

    account_df = pd.DataFrame(accounts)
    sales_df = pd.DataFrame(sales)
    targets_df = _build_targets(sales_df, account_df, month_df)
    return SyntheticData(
        months=month_df,
        regions=region_df,
        accounts=account_df,
        products=product_df,
        sales=sales_df,
        market_units=pd.DataFrame(market),
        patients=pd.DataFrame(patients),
        calls=pd.DataFrame(calls),
        targets=targets_df,
    )


def _build_targets(sales: pd.DataFrame, accounts: pd.DataFrame, months: pd.DataFrame) -> pd.DataFrame:
    """Regional monthly targets for the budget year: last year's actual units for the month x growth."""
    df = sales.merge(accounts[["account_key", "region_key"]], on="account_key")
    df = df.merge(months[["month_key", "year", "month"]], on="month_key")
    by_rm = df.groupby(["region_key", "year", "month"], as_index=False)[["units", "net_sales"]].sum()
    base_year = int(months["year"].min())
    base = by_rm[by_rm["year"] == base_year]
    rows = []
    for year in sorted(months["year"].unique()):
        if year == base_year:
            continue
        for month in months.loc[months["year"] == year, "month"]:
            for _, b in base[base["month"] == month].iterrows():
                price = b["net_sales"] / b["units"] if b["units"] else 0.0
                target_units = round(b["units"] * (1 + TARGET_GROWTH))
                rows.append(
                    {
                        "month_key": int(year) * 100 + int(month),
                        "region_key": int(b["region_key"]),
                        "target_units": int(target_units),
                        "target_net_sales": round(target_units * price, 2),
                    }
                )
    return pd.DataFrame(rows)
