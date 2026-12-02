"""Seeded synthetic order-line data for a UK online homeware retailer.

The generator models customers with latent behaviour profiles (how often they
buy, how big their baskets are, how long they stay), seasonal demand that peaks
in November and December, and genuine product affinities (a duvet cover pulls
in pillowcases, a cafetière pulls in mugs). It then injects the problems real
order exports have - duplicate lines, guest checkouts, returns, postage and test
lines - so the cleaning step has something to do.

The output mirrors a typical e-commerce order-line export: one row per invoice
line, returns as negative quantities on ``R``-prefixed invoices.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

PERIOD_START = pd.Timestamp("2024-12-01")
PERIOD_END = pd.Timestamp("2026-11-30 23:59:59")

COLUMNS = [
    "invoice_no",
    "invoice_date",
    "customer_id",
    "stock_code",
    "description",
    "category",
    "quantity",
    "unit_price",
    "region",
]

# stock_code, description, category, price (GBP), relative popularity
PRODUCTS: list[tuple[str, str, str, float, float]] = [
    ("BED001", "Linen Duvet Cover Double", "Bedding", 89.0, 5),
    ("BED002", "Linen Pillowcase Pair", "Bedding", 29.0, 4),
    ("BED003", "Cotton Fitted Sheet", "Bedding", 35.0, 5),
    ("BED004", "Waffle Bed Throw", "Bedding", 65.0, 3),
    ("BED005", "Feather Pillow", "Bedding", 25.0, 3),
    ("BTH001", "Turkish Bath Towel", "Bath", 22.0, 6),
    ("BTH002", "Turkish Hand Towel", "Bath", 12.0, 4),
    ("BTH003", "Cotton Bath Mat", "Bath", 18.0, 3),
    ("BTH004", "Stoneware Soap Dish", "Bath", 9.0, 2),
    ("KIT001", "Glass Cafetiere 8 Cup", "Kitchen", 32.0, 4),
    ("KIT002", "Stoneware Mug", "Kitchen", 8.0, 7),
    ("KIT003", "Oak Chopping Board", "Kitchen", 28.0, 3),
    ("KIT004", "Linen Tea Towel Set", "Kitchen", 14.0, 5),
    ("KIT005", "Enamel Utensil Pot", "Kitchen", 16.0, 2),
    ("DIN001", "Stoneware Dinner Plate", "Dining", 12.0, 5),
    ("DIN002", "Stoneware Side Plate", "Dining", 9.0, 4),
    ("DIN003", "Stoneware Pasta Bowl", "Dining", 11.0, 4),
    ("DIN004", "Linen Napkin Set", "Dining", 18.0, 2),
    ("DIN005", "Glass Tumbler Set", "Dining", 24.0, 3),
    ("LGT001", "Ceramic Table Lamp", "Lighting", 75.0, 3),
    ("LGT002", "Rattan Lampshade", "Lighting", 45.0, 2),
    ("LGT003", "LED Filament Bulb", "Lighting", 6.0, 3),
    ("DEC001", "Wool Cushion Cover", "Decor", 24.0, 6),
    ("DEC002", "Feather Cushion Pad", "Decor", 12.0, 3),
    ("DEC003", "Recycled Glass Vase", "Decor", 28.0, 4),
    ("DEC004", "Jute Rug 120x170", "Decor", 95.0, 2),
    ("DEC005", "Oak Picture Frame", "Decor", 19.0, 4),
    ("CAN001", "Fig Scented Candle", "Candles", 26.0, 6),
    ("CAN002", "Cedar Scented Candle", "Candles", 26.0, 4),
    ("CAN003", "Brass Candle Snuffer", "Candles", 15.0, 2),
    ("CAN004", "Reed Diffuser", "Candles", 32.0, 3),
    ("CAN005", "Long Safety Matches", "Candles", 4.0, 2),
]

# antecedent -> [(consequent, probability added to the basket)]
AFFINITIES: dict[str, list[tuple[str, float]]] = {
    "BED001": [("BED002", 0.55), ("BED003", 0.30)],
    "BED004": [("DEC001", 0.25)],
    "BTH001": [("BTH002", 0.45), ("BTH003", 0.20)],
    "KIT001": [("KIT002", 0.50)],
    "DIN001": [("DIN002", 0.45), ("DIN003", 0.40)],
    "DIN003": [("DIN004", 0.15)],
    "LGT001": [("LGT003", 0.50), ("LGT002", 0.12)],
    "LGT002": [("LGT003", 0.40)],
    "DEC001": [("DEC002", 0.40)],
    "CAN001": [("CAN005", 0.20), ("CAN003", 0.12)],
    "CAN002": [("CAN005", 0.20)],
}

# How many of an item people usually buy at once.
MULTI_BUY = {"KIT002": (2, 6), "DIN001": (2, 6), "DIN002": (2, 6), "DIN003": (2, 6), "BTH001": (1, 3)}

REGIONS = ["London", "South East", "North West", "Scotland", "Midlands", "South West", "Wales", "North East"]
REGION_WEIGHTS = [0.22, 0.18, 0.13, 0.09, 0.15, 0.11, 0.06, 0.06]

# Monthly demand multipliers (Jan..Dec): January sales, autumn nesting, Christmas peak.
SEASONALITY = np.array([1.15, 0.80, 0.85, 0.90, 0.95, 0.85, 0.80, 0.85, 1.00, 1.10, 1.45, 1.40])


@dataclass(frozen=True)
class Profile:
    """Latent behaviour of a customer type (never exposed in the output)."""

    name: str
    share: float
    orders_per_year: float
    mean_lifetime_days: float
    basket_seeds: float
    price_multiplier: float


PROFILES = [
    Profile("enthusiast", 0.10, 7.0, 900, 2.4, 1.00),
    Profile("regular", 0.25, 3.0, 600, 1.6, 1.00),
    Profile("occasional", 0.35, 1.2, 420, 1.2, 0.97),
    Profile("gifter", 0.15, 0.9, 500, 1.4, 1.00),
    Profile("one_off", 0.15, 0.4, 60, 1.0, 0.95),
]


def _season_weight(ts: pd.Timestamp) -> float:
    return float(SEASONALITY[ts.month - 1] / SEASONALITY.max())


def generate_orders(n_customers: int = 4000, seed: int = 42, dirty: bool = True) -> pd.DataFrame:
    """Generate order lines for ``n_customers`` customers over Dec 2024 - Nov 2026.

    Args:
        n_customers: Number of registered customers to simulate.
        seed: Random seed; the same seed always yields the same data.
        dirty: Inject duplicates, guest checkouts, returns, postage and test lines.

    Returns:
        Order lines with the columns in :data:`COLUMNS`.
    """
    rng = np.random.default_rng(seed)
    catalogue = {p[0]: p for p in PRODUCTS}
    codes = [p[0] for p in PRODUCTS]
    popularity = np.array([p[4] for p in PRODUCTS], dtype=float)
    popularity /= popularity.sum()

    span_days = (PERIOD_END - PERIOD_START).days
    profiles = rng.choice(len(PROFILES), size=n_customers, p=[p.share for p in PROFILES])
    # More customers acquired early on, so the book has a mix of tenures.
    acquisition = np.sort(rng.beta(1.2, 1.6, size=n_customers)) * (span_days - 1)
    rng.shuffle(acquisition)

    rows: list[tuple] = []
    invoice_counter = 500_000
    for idx in range(n_customers):
        prof = PROFILES[profiles[idx]]
        customer_id = f"C{10_001 + idx}"
        region = REGIONS[rng.choice(len(REGIONS), p=REGION_WEIGHTS)]
        start = PERIOD_START + pd.Timedelta(days=float(acquisition[idx]))
        lifetime = rng.exponential(prof.mean_lifetime_days)
        end = min(start + pd.Timedelta(days=lifetime), PERIOD_END)
        rate_per_day = prof.orders_per_year * rng.lognormal(0, 0.35) / 365.0

        # Poisson process with seasonal thinning; the first order is the acquisition date.
        order_dates = [start]
        t = start
        while True:
            t = t + pd.Timedelta(days=rng.exponential(1 / (rate_per_day * 1.0)))
            if t > end:
                break
            if rng.random() < _season_weight(t):
                order_dates.append(t)

        for when in order_dates:
            invoice_counter += 1
            invoice_no = str(invoice_counter)
            when = when.normalize() + pd.Timedelta(minutes=int(rng.integers(7 * 60, 23 * 60)))
            if when > PERIOD_END:
                when = PERIOD_END.floor("min")
            n_seeds = 1 + rng.poisson(prof.basket_seeds - 1)
            basket: dict[str, int] = {}
            for code in rng.choice(codes, size=n_seeds, p=popularity):
                basket.setdefault(code, 0)
                basket[code] += 1
                for consequent, prob in AFFINITIES.get(code, []):
                    if rng.random() < prob:
                        basket.setdefault(consequent, 1)
            for code in list(basket):
                lo, hi = MULTI_BUY.get(code, (1, 1))
                if hi > 1:
                    basket[code] = int(rng.integers(lo, hi + 1))
            for code, qty in basket.items():
                _, desc, cat, price, _ = catalogue[code]
                unit = round(price * prof.price_multiplier, 2)
                rows.append((invoice_no, when, customer_id, code, desc, cat, qty, unit, region))

    df = pd.DataFrame(rows, columns=COLUMNS)
    if dirty:
        df = _inject_noise(df, rng, invoice_counter)
    return df.sort_values(["invoice_date", "invoice_no", "stock_code"], kind="stable").reset_index(drop=True)


def _inject_noise(df: pd.DataFrame, rng: np.random.Generator, invoice_counter: int) -> pd.DataFrame:
    """Add the data-quality problems found in real order exports."""
    extras: list[pd.DataFrame] = []

    # 1. Returns: ~4% of lines come back on an R-prefixed invoice 3-30 days later.
    returned = df.sample(frac=0.04, random_state=int(rng.integers(1_000_000)))
    returns = returned.copy()
    returns["invoice_no"] = "R" + returns["invoice_no"]
    returns["invoice_date"] = returns["invoice_date"] + pd.to_timedelta(
        rng.integers(3, 31, size=len(returns)), unit="D"
    )
    returns = returns[returns["invoice_date"] <= PERIOD_END]
    returns["quantity"] = -returns["quantity"]
    extras.append(returns)

    # 2. Postage lines on ~30% of invoices, and a handful of internal test lines.
    invoices = df.drop_duplicates("invoice_no")
    postage = invoices.sample(frac=0.30, random_state=int(rng.integers(1_000_000))).copy()
    postage[["stock_code", "description", "category", "quantity", "unit_price"]] = [
        "POST",
        "Standard Delivery",
        "Non-product",
        1,
        4.95,
    ]
    extras.append(postage)
    test = invoices.sample(n=min(25, len(invoices)), random_state=int(rng.integers(1_000_000))).copy()
    test[["stock_code", "description", "category", "quantity", "unit_price"]] = [
        "TEST",
        "Test Order - Do Not Ship",
        "Non-product",
        1,
        0.0,
    ]
    extras.append(test)

    # 3. Guest checkouts: real orders with no customer id.
    df = df.copy()
    guest_invoices = invoices["invoice_no"].sample(frac=0.03, random_state=int(rng.integers(1_000_000)))
    df.loc[df["invoice_no"].isin(guest_invoices), "customer_id"] = None

    # 4. Duplicate lines from a double-fired export (~1%).
    extras.append(df.sample(frac=0.01, random_state=int(rng.integers(1_000_000))))

    out = pd.concat([df, *extras], ignore_index=True)
    # Guest flag must follow the invoice into postage/test/duplicate lines too.
    out.loc[out["invoice_no"].str.lstrip("R").isin(guest_invoices), "customer_id"] = None
    return out


def write_sample(path: str, n_rows: int = 300, seed: int = 42) -> pd.DataFrame:
    """Write the first ``n_rows`` lines of a small generated book as a CSV preview."""
    df = generate_orders(n_customers=300, seed=seed).head(n_rows)
    df.to_csv(path, index=False)
    return df
