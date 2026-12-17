"""Seeded generator for a year of synthetic EPOS (till) exports.

The business is **Saltmarsh Kitchen Group**, an invented five-site restaurant group in Kent.
The generator writes the same five files a real group would get from its till system and
its recipe-costing spreadsheet:

* ``sites.csv`` - one row per restaurant
* ``menu_price_list.csv`` - price and recipe cost per menu item, versioned by effective date
* ``checks.csv`` - one row per bill (dine-in, takeaway or delivery)
* ``check_lines.csv`` - one row per item rung up on a bill
* ``labour_daily.csv`` - rota hours and wage cost per site per day

Real till exports are messy, so the generator also plants the faults a BI developer has to
deal with: re-exported duplicate lines, voided lines, an old till button whose item code is
not on the price list, and complimentary ("comped") items that were given away.
Everything is driven by one ``numpy`` seed, so the same seed always gives the same files.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

PRICE_REVIEW_DATE = date(2026, 4, 6)
"""Date the spring menu (new prices and recipe costs) went live in every site."""

VAT_RATE = 0.20


@dataclass(frozen=True)
class Site:
    code: str
    name: str
    town: str
    seats: int
    opened: date
    demand: float  # covers per seat per day, before weekday/season effects
    delivery_share: float  # extra off-premise demand relative to dine-in
    coastal: bool
    labour_efficiency: float  # >1 means more hours than the rota model needs


SITES: tuple[Site, ...] = (
    Site("WHI", "Saltmarsh Whitstable", "Whitstable", 90, date(2019, 5, 1), 1.55, 0.18, True, 1.00),
    Site("CAN", "Saltmarsh Canterbury", "Canterbury", 110, date(2017, 3, 1), 1.45, 0.22, False, 0.97),
    Site("MAR", "Saltmarsh Margate", "Margate", 70, date(2022, 6, 1), 1.30, 0.55, True, 1.02),
    Site("ROC", "Saltmarsh Rochester", "Rochester", 80, date(2021, 9, 1), 1.35, 0.25, False, 1.00),
    Site("MAI", "Saltmarsh Maidstone", "Maidstone", 120, date(2023, 11, 1), 1.10, 0.20, False, 1.22),
)

# item_code, name, category, price inc VAT, recipe cost, popularity weight within category,
# spring price, spring cost, price elasticity used to move demand after the review.
MENU: tuple[tuple, ...] = (
    ("ST01", "Whitstable Oysters (3)", "Starters", 9.50, 3.60, 0.9, 10.50, 3.90, 1.6),
    ("ST02", "Crispy Squid", "Starters", 8.00, 1.90, 2.6, 8.50, 2.00, 0.6),
    ("ST03", "Soup of the Day", "Starters", 6.50, 1.10, 1.4, 6.50, 1.20, 0.0),
    ("ST04", "Smoked Mackerel Pate", "Starters", 7.50, 1.70, 1.0, 7.50, 1.70, 0.0),
    ("ST05", "Burrata & Heritage Tomato", "Starters", 9.00, 3.80, 0.7, 9.00, 3.90, 0.0),
    ("ST06", "Garlic Prawns", "Starters", 9.50, 3.40, 1.6, 9.50, 3.60, 0.0),
    ("MN01", "Fish & Chips", "Mains", 17.50, 4.60, 4.2, 18.50, 5.10, 0.5),
    ("MN02", "Dry-aged Sirloin Steak", "Mains", 29.00, 12.40, 1.3, 31.00, 13.30, 0.9),
    ("MN03", "Seafood Linguine", "Mains", 21.00, 6.10, 1.5, 21.00, 6.40, 0.0),
    ("MN04", "Saltmarsh Burger", "Mains", 16.50, 4.90, 3.1, 16.50, 5.40, 0.0),
    ("MN05", "Pan-roasted Hake", "Mains", 22.50, 7.80, 0.8, 21.00, 7.80, 1.4),
    ("MN06", "Wild Mushroom Risotto", "Mains", 16.00, 3.20, 0.9, 16.00, 3.20, 0.0),
    ("MN07", "Chicken Supreme", "Mains", 19.50, 5.60, 1.4, 19.50, 5.90, 0.0),
    ("MN08", "Lobster Thermidor (half)", "Mains", 34.00, 17.50, 0.4, 36.00, 18.50, 1.1),
    ("MN09", "Moules Frites", "Mains", 18.00, 4.20, 0.7, 18.00, 4.40, 0.0),
    ("MN10", "Vegan Curry", "Mains", 15.00, 2.90, 0.6, 15.00, 3.00, 0.0),
    ("SD01", "Chunky Chips", "Sides", 4.50, 0.55, 3.0, 4.75, 0.60, 0.4),
    ("SD02", "Truffle Parmesan Fries", "Sides", 6.00, 1.40, 1.3, 6.00, 1.45, 0.0),
    ("SD03", "House Salad", "Sides", 4.50, 0.90, 0.8, 4.50, 0.95, 0.0),
    ("SD04", "Tenderstem Broccoli", "Sides", 5.00, 1.30, 0.6, 5.00, 1.30, 0.0),
    ("SD05", "Onion Rings", "Sides", 4.50, 0.70, 1.1, 4.50, 0.75, 0.0),
    ("DS01", "Sticky Toffee Pudding", "Desserts", 8.00, 1.30, 2.8, 8.50, 1.40, 0.5),
    ("DS02", "Lemon Posset", "Desserts", 7.50, 1.00, 0.9, 7.50, 1.00, 0.0),
    ("DS03", "Chocolate Fondant", "Desserts", 8.50, 1.90, 1.6, 8.50, 2.00, 0.0),
    ("DS04", "Kentish Cheeseboard", "Desserts", 11.00, 4.60, 0.6, 11.00, 4.80, 0.0),
    ("DS05", "Ice Cream (3 scoops)", "Desserts", 6.00, 1.10, 1.0, 6.00, 1.10, 0.0),
    ("DR01", "Kentish Pale Ale (pint)", "Drinks", 6.50, 1.70, 3.4, 6.80, 1.80, 0.5),
    ("DR02", "House White (175ml)", "Drinks", 7.50, 1.50, 2.4, 7.50, 1.60, 0.0),
    ("DR03", "House Red (175ml)", "Drinks", 7.50, 1.50, 1.7, 7.50, 1.60, 0.0),
    ("DR04", "English Sparkling (glass)", "Drinks", 11.00, 3.30, 0.5, 11.00, 3.30, 0.0),
    ("DR05", "Soft Drink", "Drinks", 3.50, 0.45, 2.9, 3.75, 0.50, 0.4),
    ("DR06", "Coffee", "Drinks", 3.20, 0.35, 2.2, 3.20, 0.35, 0.0),
    ("DR07", "Signature Cocktail", "Drinks", 11.50, 2.40, 0.9, 11.50, 2.50, 0.0),
)

# Expected number of items per cover by category, for dine-in and off-premise orders.
ATTACH_RATE = {
    "Starters": (0.42, 0.20),
    "Mains": (0.95, 0.98),
    "Sides": (0.38, 0.55),
    "Desserts": (0.30, 0.12),
    "Drinks": (1.35, 0.35),
}
WEEKDAY_FACTOR = (0.70, 0.72, 0.82, 0.95, 1.30, 1.50, 1.15)  # Mon..Sun
MONTH_FACTOR = {1: 0.74, 2: 0.82, 3: 0.90, 4: 0.98, 5: 1.02, 6: 1.08,
                7: 1.18, 8: 1.24, 9: 1.00, 10: 0.94, 11: 0.92, 12: 1.20}  # fmt: skip
COASTAL_SUMMER_BOOST = {6: 1.10, 7: 1.25, 8: 1.30}
DELIVERY_COMMISSION = 0.30
HOURLY_RATE = 13.40
UNKNOWN_ITEM_CODE = "XX99"
PARTY_SIZES = np.array([1, 2, 2, 2, 3, 4, 4, 5, 6])


def _menu_frame() -> pd.DataFrame:
    cols = ["item_code", "item_name", "category", "price", "cost", "weight", "new_price", "new_cost", "e"]
    return pd.DataFrame(MENU, columns=cols)


def build_price_list() -> pd.DataFrame:
    """Return the versioned price list: one row per item per price/cost change."""
    menu = _menu_frame()
    autumn = menu.assign(effective_from=date(2025, 10, 1))
    autumn = autumn.rename(columns={"price": "price_inc_vat", "cost": "recipe_cost"})
    changed = menu[(menu.new_price != menu.price) | (menu.new_cost != menu.cost)]
    spring = changed.assign(effective_from=PRICE_REVIEW_DATE)
    spring = spring.drop(columns=["price", "cost"]).rename(
        columns={"new_price": "price_inc_vat", "new_cost": "recipe_cost"}
    )
    keep = ["item_code", "item_name", "category", "price_inc_vat", "recipe_cost", "effective_from"]
    out = pd.concat([autumn[keep], spring[keep]], ignore_index=True)
    return out.sort_values(["item_code", "effective_from"]).reset_index(drop=True)


def _item_weights(menu: pd.DataFrame, after_review: bool) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Choice probabilities per category; after the review demand moves with price elasticity."""
    weights: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for category, grp in menu.groupby("category", sort=False):
        w = grp["weight"].to_numpy(dtype=float)
        if after_review:
            ratio = grp["new_price"].to_numpy() / grp["price"].to_numpy()
            w = w * ratio ** (-grp["e"].to_numpy() * 2.0)  # elasticity of the item's share
        weights[str(category)] = (grp["item_code"].to_numpy(), w / w.sum())
    return weights


def _price_lookup(menu: pd.DataFrame) -> tuple[dict[str, float], dict[str, float]]:
    return dict(zip(menu.item_code, menu.price, strict=True)), dict(
        zip(menu.item_code, menu.new_price, strict=True)
    )


def generate(
    out_dir: str | Path,
    seed: int = 42,
    start: date = date(2025, 10, 1),
    end: date = date(2026, 9, 30),
    scale: float = 1.0,
) -> dict[str, int]:
    """Write the five raw CSV files to ``out_dir`` and return row counts per file.

    ``scale`` multiplies demand; tests use a small scale and a short date range to stay fast.
    """
    rng = np.random.default_rng(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    menu = _menu_frame()
    weights = {False: _item_weights(menu, False), True: _item_weights(menu, True)}
    old_price, new_price = _price_lookup(menu)
    days = pd.date_range(start, end, freq="D")

    sites = pd.DataFrame(
        [
            {
                "site_code": s.code,
                "site_name": s.name,
                "town": s.town,
                "seats": s.seats,
                "opened_on": s.opened.isoformat(),
            }
            for s in SITES
        ]
    )

    checks, labour = [], []
    for s in SITES:
        for d in days:
            season = MONTH_FACTOR[d.month] * (COASTAL_SUMMER_BOOST.get(d.month, 1.0) if s.coastal else 1.0)
            mu_covers = s.seats * s.demand * WEEKDAY_FACTOR[d.weekday()] * season * scale
            covers_today = rng.poisson(mu_covers)
            # dine-in tables: party sizes 1-6
            draws = rng.choice(PARTY_SIZES, size=max(covers_today, 1))
            n_parties = int(np.searchsorted(np.cumsum(draws), covers_today) + 1) if covers_today else 0
            parties = draws[:n_parties].tolist()
            n_off = rng.poisson(mu_covers / 2.3 * s.delivery_share)
            channels = ["DINE_IN"] * len(parties) + list(
                rng.choice(["TAKEAWAY", "DELIVERY"], size=n_off, p=[0.35, 0.65])
            )
            covers = parties + list(rng.choice([1, 1, 2, 2, 3], size=n_off))
            lunch = rng.random(len(channels)) < (0.45 if d.weekday() >= 5 else 0.33)
            hour = np.where(lunch, rng.integers(12, 15, len(channels)), rng.integers(17, 22, len(channels)))
            minute = rng.integers(0, 60, len(channels))
            for ch, cv, hh, mm in zip(channels, covers, hour, minute, strict=True):
                checks.append((s.code, f"{d.date().isoformat()} {hh:02d}:{mm:02d}:00", ch, cv))
            needed_hours = 26 + 0.50 * covers_today + 0.30 * n_off
            hours = round(needed_hours * s.labour_efficiency * rng.normal(1.0, 0.04), 1)
            cost = round(hours * HOURLY_RATE * rng.normal(1.0, 0.02), 2)
            labour.append((s.code, d.date().isoformat(), hours, cost))

    chk = pd.DataFrame(checks, columns=["site_code", "opened_at", "channel", "covers"])
    chk.insert(0, "check_id", [f"C{i:07d}" for i in range(1, len(chk) + 1)])

    # ---- lines: draw items per cover per category, vectorised -----------------------------
    covers_arr = chk["covers"].to_numpy()
    off_premise = (chk["channel"] != "DINE_IN").to_numpy()
    after = (pd.to_datetime(chk["opened_at"]).dt.date >= PRICE_REVIEW_DATE).to_numpy()
    parts = []
    for category, (dine_rate, off_rate) in ATTACH_RATE.items():
        rate = np.where(off_premise, off_rate, dine_rate) * covers_arr
        n_items = rng.poisson(rate)
        idx = np.repeat(np.arange(len(chk)), n_items)
        codes = np.empty(len(idx), dtype=object)
        for flag in (False, True):
            mask = after[idx] == flag
            items, p = weights[flag][category]
            codes[mask] = rng.choice(items, size=int(mask.sum()), p=p)
        parts.append(pd.DataFrame({"row": idx, "item_code": codes}))
    lines = pd.concat(parts, ignore_index=True)
    lines = lines.groupby(["row", "item_code"], sort=True).size().rename("qty").reset_index()
    lines["check_id"] = chk["check_id"].to_numpy()[lines["row"]]
    is_after = after[lines["row"]]
    lines["unit_price_inc_vat"] = np.where(
        is_after, lines["item_code"].map(new_price), lines["item_code"].map(old_price)
    )
    n = len(lines)
    lines["is_comp"] = rng.random(n) < 0.012
    lines.loc[lines["is_comp"], "unit_price_inc_vat"] = 0.0
    lines["line_status"] = np.where(rng.random(n) < 0.015, "VOID", "OK")
    ghost = rng.random(n) < 0.0008  # an old till button nobody removed
    lines.loc[ghost, "item_code"] = UNKNOWN_ITEM_CODE
    lines.insert(0, "line_id", [f"L{i:08d}" for i in range(1, n + 1)])
    lines = lines[["line_id", "check_id", "item_code", "qty", "unit_price_inc_vat", "is_comp", "line_status"]]
    dupes = lines.sample(frac=0.003, random_state=seed)  # re-exported rows
    lines = pd.concat([lines, dupes], ignore_index=True).sort_values("line_id", kind="stable")

    lab = pd.DataFrame(labour, columns=["site_code", "business_date", "labour_hours", "labour_cost"])
    price_list = build_price_list()

    sites.to_csv(out / "sites.csv", index=False)
    price_list.to_csv(out / "menu_price_list.csv", index=False)
    chk.to_csv(out / "checks.csv", index=False)
    lines.to_csv(out / "check_lines.csv", index=False, float_format="%.2f")
    lab.to_csv(out / "labour_daily.csv", index=False)
    return {
        "sites": len(sites),
        "menu_price_list": len(price_list),
        "checks": len(chk),
        "check_lines": len(lines),
        "labour_daily": len(lab),
    }
