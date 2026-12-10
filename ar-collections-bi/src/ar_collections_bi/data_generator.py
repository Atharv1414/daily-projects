"""Seeded synthetic ledger for Holloway Trade Supplies, a fictional UK builders' merchant.

The generator produces the rows for every table in ``sql/schema.sql``: trade customers, credit
controllers, sales invoices, cash receipts and write-offs. Business effects are built in on
purpose so the BI layer has something real to find:

* Housebuilders are on 60-day terms and, from April 2026, pay about ten days later than before
  (a housing-market slowdown).
* Customers in risk band D pay late, hit cash-flow problems most often and account for almost
  all bad debt.
* One credit controller carries an oversized portfolio and collects later than the others.
* Disputed invoices, mostly pricing discrepancies, are paid weeks later than clean ones.
* Invoices that fall due over Christmas are paid about a week late.

The same seed always produces the same ledger.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

HISTORY_START = date(2024, 7, 1)
REPORT_START = date(2025, 1, 1)
AS_OF = date(2026, 11, 30)
DATE_DIM_END = date(2027, 3, 31)

REGIONS = ["London & South East", "Midlands", "North", "Scotland"]
REGION_WEIGHTS = [0.36, 0.24, 0.26, 0.14]

#: segment -> (customer share, payment terms in days, invoices per month, log-mean amount, base days late)
SEGMENTS: dict[str, tuple[float, int, float, float, float]] = {
    "Housebuilder": (0.14, 60, 5.0, 8.3, 5.0),
    "Contractor": (0.46, 30, 3.5, 7.0, 4.0),
    "Retailer": (0.24, 45, 4.0, 7.4, -1.0),
    "Public Sector": (0.16, 30, 2.0, 7.8, 1.0),
}

RISK_BANDS = ["A", "B", "C", "D"]
RISK_WEIGHTS = [0.30, 0.35, 0.25, 0.10]
RISK_DAYS_LATE = {"A": -4.0, "B": 0.0, "C": 5.0, "D": 18.0}
RISK_WRITE_OFF = {"A": 0.0, "B": 0.0, "C": 0.002, "D": 0.035}
#: chance an invoice hits a cash-flow problem and is paid very late (exponential tail, mean 35 days)
RISK_SLOW_PAY = {"A": 0.02, "B": 0.04, "C": 0.08, "D": 0.20}
SLOW_PAY_MEAN_DAYS = 35.0

#: collector -> (team region, extra days late on their portfolio, share of the region's customers)
COLLECTORS: list[tuple[str, str, float, float]] = [
    ("Priya Shah", "London & South East", 0.0, 0.40),
    ("Tom Barker", "London & South East", 12.0, 0.60),
    ("Aisha Okafor", "Midlands", 1.0, 1.00),
    ("Gareth Lewis", "North", 0.0, 0.55),
    ("Hannah Reid", "North", 2.0, 0.45),
    ("Callum Fraser", "Scotland", 1.0, 1.00),
]

DISPUTE_RATE = 0.06
#: reason -> (share of disputes, typical extra days before the invoice is paid)
DISPUTE_REASONS: dict[str, tuple[float, float]] = {
    "Pricing discrepancy": (0.42, 48.0),
    "Short delivery": (0.22, 30.0),
    "Damaged goods": (0.14, 36.0),
    "PO number missing": (0.12, 16.0),
    "Duplicate invoice": (0.06, 12.0),
    "Other": (0.04, 25.0),
}
PAYMENT_METHODS = {"BACS": 0.70, "Direct Debit": 0.15, "Card": 0.10, "Cheque": 0.05}
HOUSEBUILDER_SLOWDOWN_FROM = date(2026, 4, 1)
HOUSEBUILDER_SLOWDOWN_DAYS = 10.0
WRITE_OFF_AFTER_DAYS_PAST_DUE = 180

_NAME_PREFIX = [
    "Ashford",
    "Brook",
    "Calder",
    "Dunmore",
    "Elmwood",
    "Fairfield",
    "Glen",
    "Hart",
    "Ivy",
    "Juniper",
    "Kingsway",
    "Larch",
    "Marsh",
    "Norton",
    "Oakley",
    "Penrose",
    "Quarry",
    "Redhill",
    "Stanton",
    "Thorpe",
    "Upton",
    "Vale",
    "Westcott",
    "Yardley",
]
_NAME_SUFFIX = {
    "Housebuilder": ["Homes", "Developments", "Living", "Estates"],
    "Contractor": ["Building Ltd", "Construction", "Contractors", "Roofing", "Joinery", "Plastering"],
    "Retailer": ["DIY", "Timber & Tools", "Home Centre", "Hardware"],
    "Public Sector": ["Council", "Housing Trust", "Academy Trust", "NHS Estates"],
}


@dataclass(frozen=True)
class Ledger:
    """All generated tables, keyed by table name, ready to load in dependency order."""

    tables: dict[str, pd.DataFrame]

    def __getitem__(self, name: str) -> pd.DataFrame:
        return self.tables[name]


def _pick(rng: np.random.Generator, options: dict[str, float], size: int) -> np.ndarray:
    keys = list(options)
    weights = np.array(list(options.values()), dtype=float)
    return rng.choice(keys, size=size, p=weights / weights.sum())


def build_dim_date(start: date = HISTORY_START, end: date = DATE_DIM_END) -> pd.DataFrame:
    """Calendar dimension keyed on the date itself, with month-end and fiscal attributes."""
    days = pd.date_range(start, end, freq="D")
    frame = pd.DataFrame({"date_key": days.date})
    frame["year"] = days.year
    frame["quarter"] = days.quarter
    frame["month"] = days.month
    frame["month_name"] = days.strftime("%b %Y")
    frame["month_start"] = days.to_period("M").start_time.date
    frame["is_month_end"] = days.is_month_end
    # UK retail-style fiscal year starting 1 April.
    frame["fiscal_year"] = np.where(days.month >= 4, days.year + 1, days.year)
    frame["is_weekday"] = days.day_of_week < 5
    return frame


def build_dim_ageing_bucket() -> pd.DataFrame:
    """Ageing buckets as a banding dimension joined with a range condition."""
    return pd.DataFrame(
        {
            "bucket_key": [1, 2, 3, 4, 5],
            "bucket_label": ["Current", "1-30", "31-60", "61-90", "90+"],
            "min_days_past_due": [-10_000, 1, 31, 61, 91],
            "max_days_past_due": [0, 30, 60, 90, 100_000],
        }
    )


def build_dim_collector() -> pd.DataFrame:
    """Credit controllers and the region their team covers."""
    return pd.DataFrame(
        {
            "collector_key": range(1, len(COLLECTORS) + 1),
            "collector_name": [c[0] for c in COLLECTORS],
            "team_region": [c[1] for c in COLLECTORS],
        }
    )


def build_dim_customer(rng: np.random.Generator, n_customers: int) -> pd.DataFrame:
    """Trade accounts with segment, region, terms, credit limit, risk band and collector."""
    segment_names = list(SEGMENTS)
    seg_weights = np.array([SEGMENTS[s][0] for s in segment_names])
    segments = rng.choice(segment_names, size=n_customers, p=seg_weights / seg_weights.sum())
    regions = rng.choice(REGIONS, size=n_customers, p=REGION_WEIGHTS)
    bands = rng.choice(RISK_BANDS, size=n_customers, p=RISK_WEIGHTS)

    collector_keys = np.empty(n_customers, dtype=int)
    for region in REGIONS:
        idx = np.flatnonzero(regions == region)
        team = [(k + 1, c[3]) for k, c in enumerate(COLLECTORS) if c[1] == region]
        keys = np.array([t[0] for t in team])
        weights = np.array([t[1] for t in team])
        collector_keys[idx] = rng.choice(keys, size=idx.size, p=weights / weights.sum())

    # Account size multiplier: some customers buy far more than others.
    scales = rng.lognormal(0.0, 0.5, size=n_customers)
    names, terms, limits = [], [], []
    used: set[str] = set()
    for i, seg in enumerate(segments):
        while True:
            name = f"{rng.choice(_NAME_PREFIX)} {rng.choice(_NAME_SUFFIX[seg])}"
            if name in used:
                name = f"{name} ({regions[i].split()[0]})"
            if name not in used:
                break
        used.add(name)
        names.append(name)
        _, term, per_month, log_mean, _ = SEGMENTS[seg]
        terms.append(term)
        expected_month = per_month * scales[i] ** 1.5 * np.exp(log_mean + 0.5 * 0.8**2)
        # Limit covers the terms period plus about five weeks of slippage, rounded to £5k.
        cover_months = term / 30 + 1.25
        limits.append(max(5_000, int(round(expected_month * cover_months / 5_000)) * 5_000))

    return pd.DataFrame(
        {
            "customer_key": range(1, n_customers + 1),
            "account_code": [f"HTS{10_000 + i:05d}" for i in range(1, n_customers + 1)],
            "customer_name": names,
            "segment": segments,
            "region": regions,
            "payment_terms_days": terms,
            "credit_limit": np.array(limits, dtype=float),
            "risk_band": bands,
            "collector_key": collector_keys,
            "account_scale": scales,
        }
    )


def _invoices(rng: np.random.Generator, customers: pd.DataFrame) -> pd.DataFrame:
    months = pd.period_range(HISTORY_START, AS_OF, freq="M")
    rows: list[pd.DataFrame] = []
    for cust in customers.itertuples(index=False):
        _, _, per_month, log_mean, _ = SEGMENTS[cust.segment]
        scale = cust.account_scale
        counts = rng.poisson(per_month * scale, size=len(months))
        total = int(counts.sum())
        if total == 0:
            continue
        month_idx = np.repeat(np.arange(len(months)), counts)
        starts = np.array([months[m].start_time.date() for m in month_idx])
        lengths = np.array([months[m].days_in_month for m in month_idx])
        offsets = (rng.random(total) * lengths).astype(int)
        inv_dates = starts + np.array([timedelta(days=int(o)) for o in offsets])
        amounts = np.round(rng.lognormal(log_mean, 0.8, size=total) * np.sqrt(scale), 2)
        rows.append(
            pd.DataFrame(
                {
                    "customer_key": cust.customer_key,
                    "invoice_date": inv_dates,
                    "amount": np.clip(amounts, 25.0, None),
                }
            )
        )
    inv = pd.concat(rows, ignore_index=True)
    inv = inv[inv["invoice_date"] <= AS_OF].sort_values(["invoice_date", "customer_key"], kind="stable")
    inv = inv.reset_index(drop=True)
    inv.insert(0, "invoice_key", np.arange(1, len(inv) + 1))
    inv.insert(1, "invoice_no", [f"INV-{500_000 + k}" for k in inv["invoice_key"]])
    return inv


def generate(seed: int = 42, n_customers: int = 420) -> Ledger:
    """Generate the full ledger for ``n_customers`` trade accounts.

    Args:
        seed: Random seed; the same seed always yields identical tables.
        n_customers: Number of trade accounts.

    Returns:
        A :class:`Ledger` with ``dim_date``, ``dim_ageing_bucket``, ``dim_collector``,
        ``dim_customer``, ``fact_invoice``, ``fact_payment`` and ``etl_batch``.
    """
    rng = np.random.default_rng(seed)
    customers = build_dim_customer(rng, n_customers)
    inv = _invoices(rng, customers)
    cust = customers.set_index("customer_key").loc[inv["customer_key"]].reset_index()
    n = len(inv)

    terms = cust["payment_terms_days"].to_numpy()
    inv["due_date"] = inv["invoice_date"] + pd.to_timedelta(terms, unit="D").to_pytimedelta()

    disputed = rng.random(n) < DISPUTE_RATE
    reasons = np.where(disputed, _pick(rng, {r: v[0] for r, v in DISPUTE_REASONS.items()}, n), None)
    inv["is_disputed"] = disputed
    inv["dispute_reason"] = reasons

    # Days late relative to the due date: segment + risk band + collector + disputes + timing effects.
    seg_late = cust["segment"].map({s: v[4] for s, v in SEGMENTS.items()}).to_numpy()
    band_late = cust["risk_band"].map(RISK_DAYS_LATE).to_numpy()
    coll_late = cust["collector_key"].map({k + 1: c[2] for k, c in enumerate(COLLECTORS)}).to_numpy()
    slowdown = np.where(
        (cust["segment"].to_numpy() == "Housebuilder")
        & (inv["invoice_date"].to_numpy() >= HOUSEBUILDER_SLOWDOWN_FROM),
        HOUSEBUILDER_SLOWDOWN_DAYS,
        0.0,
    )
    due = pd.to_datetime(inv["due_date"])
    christmas = np.where(
        ((due.dt.month == 12) & (due.dt.day >= 18)) | ((due.dt.month == 1) & (due.dt.day <= 3)), 7, 0
    )
    reason_delay = pd.Series(reasons).map({r: v[1] for r, v in DISPUTE_REASONS.items()}).to_numpy(float)
    dispute_delay = np.where(disputed, rng.gamma(4.0, np.nan_to_num(reason_delay) / 4.0), 0.0)
    slow_pay = rng.random(n) < cust["risk_band"].map(RISK_SLOW_PAY).to_numpy()
    tail = np.where(slow_pay, rng.exponential(SLOW_PAY_MEAN_DAYS, n), 0.0)
    noise = rng.normal(0, 7, n)
    late = seg_late + band_late + coll_late + slowdown + christmas + dispute_delay + tail + noise
    late = np.maximum(late, -(terms - 1)).round().astype(int)
    final_pay = inv["due_date"].to_numpy() + np.array([timedelta(days=int(d)) for d in late])

    write_off = rng.random(n) < cust["risk_band"].map(RISK_WRITE_OFF).to_numpy()
    partial = (rng.random(n) < 0.15) | write_off

    payments: list[tuple[int, int, date, float]] = []
    wo_amount = np.zeros(n)
    wo_date: list[date | None] = [None] * n
    amounts = inv["amount"].to_numpy()
    cust_keys = inv["customer_key"].to_numpy()
    inv_dates = inv["invoice_date"].to_numpy()
    due_dates = inv["due_date"].to_numpy()
    for i in range(n):
        amount = amounts[i]
        if write_off[i]:
            first_share = rng.uniform(0.0, 0.3)
            first_amt = round(amount * first_share, 2)
            first_date = inv_dates[i] + timedelta(days=int(rng.integers(30, 90)))
            if first_amt > 0 and first_date <= AS_OF:
                payments.append((i, cust_keys[i], first_date, first_amt))
            w_date = due_dates[i] + timedelta(days=WRITE_OFF_AFTER_DAYS_PAST_DUE)
            if w_date <= AS_OF:
                paid = first_amt if first_date <= AS_OF else 0.0
                wo_amount[i] = round(amount - paid, 2)
                wo_date[i] = w_date
            continue
        if partial[i]:
            first_amt = round(amount * rng.uniform(0.5, 0.8), 2)
            first_date = max(
                final_pay[i] - timedelta(days=int(rng.integers(10, 31))), inv_dates[i] + timedelta(1)
            )
            if first_date <= AS_OF:
                payments.append((i, cust_keys[i], first_date, first_amt))
            if final_pay[i] <= AS_OF:
                payments.append((i, cust_keys[i], final_pay[i], round(amount - first_amt, 2)))
        elif final_pay[i] <= AS_OF:
            payments.append((i, cust_keys[i], final_pay[i], amount))

    pay = pd.DataFrame(payments, columns=["row", "customer_key", "payment_date", "amount"])
    pay = pay.sort_values(["payment_date", "row"], kind="stable").reset_index(drop=True)
    pay.insert(0, "payment_key", np.arange(1, len(pay) + 1))
    pay.insert(1, "invoice_key", inv["invoice_key"].to_numpy()[pay.pop("row").to_numpy()])
    pay["payment_method"] = _pick(rng, PAYMENT_METHODS, len(pay))

    inv["written_off_amount"] = wo_amount
    inv["written_off_date"] = wo_date

    etl_batch = pd.DataFrame(
        {"batch_id": [1], "seed": [seed], "report_start": [REPORT_START], "as_of_date": [AS_OF]}
    )
    return Ledger(
        {
            "dim_date": build_dim_date(),
            "dim_ageing_bucket": build_dim_ageing_bucket(),
            "dim_collector": build_dim_collector(),
            "dim_customer": customers.drop(columns="account_scale"),
            "fact_invoice": inv,
            "fact_payment": pay,
            "etl_batch": etl_batch,
        }
    )
