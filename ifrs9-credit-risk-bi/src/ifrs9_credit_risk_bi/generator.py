"""Three years of month-end extracts for an invented bank, reproducible from a seed.

Accounts move through arrears month by month. The bank's own PD model is not told the truth: its
first version was built in good years and underestimates unsecured defaults, which the calibration
report has to find. The extracts are then made as untidy as real ones.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

FIRST_MONTH = "2023-12"
MONTHS = 36
MODEL_V2_MONTH = 22  # index of October 2025
GRADES = 8
DEFAULT_ARREARS = 3  # payments missed, so 90 days past due

# product: code, mean balance, sd of log, term months, rate, secured, share of book, miss factor
PRODUCTS = {
    "MTG": dict(name="Mortgage", size=165_000, spread=0.5, term=(180, 360), rate=0.046, life=10.0),
    "PLN": dict(name="Personal loan", size=8_500, spread=0.6, term=(24, 72), rate=0.089, life=10.0),
    "CRD": dict(name="Credit card", size=2_600, spread=0.8, term=(999, 999), rate=0.219, life=3.0),
    "MOT": dict(
        name="Motor finance", size=14_500, spread=0.4, term=(36, 60), rate=0.079, life=10.0
    ),
    "SME": dict(
        name="SME term loan", size=92_000, spread=0.9, term=(36, 120), rate=0.083, life=10.0
    ),
}
CCF = {"MTG": 0.0, "PLN": 0.0, "CRD": 0.45, "MOT": 0.0, "SME": 0.0}
LGD = {"MTG": 0.12, "PLN": 0.68, "CRD": 0.74, "MOT": 0.42, "SME": 0.48}
BRANDS = {"PEN": "Pennard Bank", "TID": "Tidewell Direct", "COR": "Corran Business"}
BOOK = [  # brand, product, share of accounts
    ("PEN", "MTG", 0.20),
    ("PEN", "CRD", 0.17),
    ("PEN", "PLN", 0.11),
    ("TID", "CRD", 0.18),
    ("TID", "PLN", 0.14),
    ("TID", "MOT", 0.10),
    ("COR", "SME", 0.06),
    ("COR", "MOT", 0.04),
]
REGIONS = ["London", "South East", "Midlands", "North West", "Yorkshire", "Scotland", "Wales"]
# 12-month PD by grade 1 (best) to 8 (worst), before product factors
GRADE_PD = np.array([0.0008, 0.002, 0.0045, 0.009, 0.018, 0.038, 0.085, 0.22])
PRODUCT_PD = {"MTG": 0.45, "PLN": 1.1, "CRD": 1.2, "MOT": 0.9, "SME": 1.3}
TRUE_FACTOR = {"MTG": 1.0, "PLN": 1.45, "CRD": 1.55, "MOT": 1.05, "SME": 1.1}
V2_FACTOR = {"MTG": 1.0, "PLN": 1.42, "CRD": 1.5, "MOT": 1.05, "SME": 1.1}
GRADE_MIX = np.array([0.10, 0.19, 0.24, 0.20, 0.14, 0.08, 0.04, 0.01])


@dataclass(frozen=True)
class Extracts:
    accounts: pd.DataFrame
    ledger: pd.DataFrame
    events: pd.DataFrame
    model_parameters: pd.DataFrame
    scenarios: pd.DataFrame
    overlays: pd.DataFrame
    general_ledger: pd.DataFrame
    reconciling_items: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        return {name: getattr(self, name) for name in self.__dataclass_fields__}


def month_ends() -> pd.DatetimeIndex:
    return pd.period_range(FIRST_MONTH, periods=MONTHS, freq="M").to_timestamp("M").normalize()


def economy() -> np.ndarray:
    """Stress on payments by month: calm, a squeeze that peaks in spring 2026, then easing."""
    t = np.arange(MONTHS)
    return 0.92 + 0.42 * np.exp(-(((t - 28) / 6.5) ** 2))


def _parameters() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    months = month_ends()
    rows = []
    for version, start, factors in (
        ("v1", 0, dict.fromkeys(PRODUCTS, 1.0)),
        ("v2", MODEL_V2_MONTH, V2_FACTOR),
    ):
        for code in PRODUCTS:
            for grade in range(1, GRADES + 1):
                pd_12m = min(0.6, GRADE_PD[grade - 1] * PRODUCT_PD[code] * factors[code])
                rows.append((version, months[start], code, grade, round(pd_12m, 6), LGD[code]))
    model = pd.DataFrame(
        rows, columns=["model_version", "effective_from", "product", "grade", "pd_12m", "lgd"]
    )
    # Scenario sets are agreed quarterly. The committee sees the squeeze coming, a little late.
    names = ["upside", "base", "downside", "severe"]
    weight_sets = [(0.2, 0.5, 0.25, 0.05), (0.1, 0.5, 0.3, 0.1), (0.15, 0.5, 0.28, 0.07)]
    stress = economy()
    sets = []
    for quarter, index in enumerate(range(0, MONTHS, 3)):
        outlook = stress[max(0, index - 1)]
        weights = weight_sets[0] if index < 21 else weight_sets[1] if index < 33 else weight_sets[2]
        for name, weight, pd_x, lgd_x in zip(
            names, weights, (0.75, 1.0, 1.6, 2.6), (0.92, 1.0, 1.15, 1.4), strict=True
        ):
            sets.append(
                (
                    f"S{quarter + 1:02d}",
                    months[index],
                    name,
                    weight,
                    round(pd_x * outlook, 4),
                    lgd_x,
                )
            )
    scenarios = pd.DataFrame(
        sets,
        columns=["scenario_set", "effective_from", "scenario", "weight", "pd_mult", "lgd_mult"],
    )
    overlays = pd.DataFrame(
        [
            ("CRD", months[16], months[MODEL_V2_MONTH - 1], 0.25, "Known model weakness on cards"),
            ("PLN", months[16], months[MODEL_V2_MONTH - 1], 0.20, "Known model weakness on loans"),
            ("SME", months[26], months[MONTHS - 1], 0.12, "Energy costs not in the model yet"),
        ],
        columns=["product", "from_month", "to_month", "uplift", "reason"],
    )
    return model, scenarios, overlays


class _Book:
    """All accounts as parallel arrays."""

    def __init__(self, rng: np.random.Generator, opening: int, monthly: int) -> None:
        self.rng = rng
        total = opening + monthly * (MONTHS - 1)
        shares = np.array([b[2] for b in BOOK])
        pick = rng.choice(len(BOOK), total, p=shares / shares.sum())
        self.brand = np.array([b[0] for b in BOOK])[pick]
        self.product = np.array([b[1] for b in BOOK])[pick]
        self.region = rng.choice(REGIONS, total, p=[0.2, 0.2, 0.18, 0.15, 0.11, 0.1, 0.06])
        self.start = np.concatenate([np.full(opening, 0), np.repeat(np.arange(1, MONTHS), monthly)])
        self.term = np.zeros(total, dtype=int)
        self.amount = np.zeros(total)
        self.rate = np.zeros(total)
        for code, p in PRODUCTS.items():
            mask = self.product == code
            n = int(mask.sum())
            self.term[mask] = rng.integers(p["term"][0], p["term"][1] + 1, n)
            size = p["size"] * np.exp(rng.normal(0, p["spread"], n) - p["spread"] ** 2 / 2)
            self.amount[mask] = np.round(size, -1)
            self.rate[mask] = np.round(p["rate"] + rng.normal(0, 0.008, n), 4).clip(0.02)
        # The opening book was lent over the years before; newer lending is all from this month.
        age = np.zeros(total, dtype=int)
        age[:opening] = (rng.beta(1, 1.6, opening) * np.minimum(self.term[:opening], 84)).astype(
            int
        )
        self.age = age
        self.grade0 = rng.choice(np.arange(1, GRADES + 1), total, p=GRADE_MIX)
        squeeze = (self.start > 18) & np.isin(self.product, ["CRD", "PLN"]) & (self.brand == "TID")
        worse = squeeze & (rng.random(total) < 0.45)  # Tidewell loosens its lending in mid 2025
        self.grade0 = np.where(worse, np.minimum(7, self.grade0 + 2), self.grade0)
        self.grade = self.grade0.copy()
        drift = rng.integers(-1, 2, opening)
        self.grade[:opening] = np.clip(self.grade[:opening] + drift, 1, GRADES)
        self.id = np.array([f"A{i:06d}" for i in range(1, total + 1)])
        self.is_card = self.product == "CRD"
        self.limit = np.where(
            self.is_card, np.round(self.amount * rng.uniform(1.6, 3.5, total), -2), 0
        )
        monthly_rate = self.rate / 12
        growth = (1 + monthly_rate) ** np.minimum(self.term, 400)
        self.payment = np.where(self.is_card, 0, self.amount * monthly_rate * growth / (growth - 1))
        paid = (1 + monthly_rate) ** age
        outstanding = self.amount * paid - self.payment * (paid - 1) / monthly_rate
        self.balance = np.where(self.is_card, self.amount, np.maximum(outstanding, 0))
        self.missed = np.zeros(total, dtype=int)
        in_arrears = (np.arange(total) < opening) & (rng.random(total) < 0.02)
        self.missed[in_arrears] = rng.integers(1, 5, int(in_arrears.sum()))
        self.open = np.arange(total) < opening

    def step(self, stress: float) -> np.ndarray:
        """One month for every open account. Returns the accounts that missed a payment."""
        rng, n = self.rng, len(self.id)
        truth = np.vectorize(PRODUCT_PD.get)(self.product) * np.vectorize(TRUE_FACTOR.get)(
            self.product
        )
        miss = np.clip(GRADE_PD[self.grade - 1] * truth * stress / 2.6, 0, 0.5)
        u = rng.random(n)
        m = self.missed
        worse = np.select([m == 0, m == 1, m == 2], [u < miss, u < 0.36, u < 0.52], u < 0.9)
        cure_odds = np.select([m == 1, m == 2, m >= 3], [0.48, 0.26, 0.035], 0.0)
        cured = ~worse & (
            rng.random(n) < cure_odds / np.where(m == 1, 0.64, np.where(m == 2, 0.48, 0.1))
        )
        self.missed = np.where(~self.open, 0, np.where(worse, m + 1, np.where(cured, 0, m)))
        interest = self.balance * self.rate / 12
        paying = self.open & ~worse & (self.missed == 0)
        loan = np.where(paying, self.balance + interest - self.payment, self.balance + interest)
        spend = np.clip(self.balance * np.exp(rng.normal(0.0, 0.10, n)), 20, self.limit)
        card = np.where(paying, spend, np.minimum(self.balance + interest, self.limit * 1.1))
        self.balance = np.where(self.open, np.where(self.is_card, card, np.maximum(loan, 0)), 0)
        return worse


def generate(seed: int = 7, opening: int = 22_000, monthly: int = 480) -> Extracts:
    rng = np.random.default_rng(seed)
    months = month_ends()
    stress = economy()
    book = _Book(rng, opening, monthly)
    snapshots, events = [], []

    for t, month in enumerate(months):
        if t > 0:
            book.step(stress[t])
            fresh = book.start == t
            book.open |= fresh
            book.balance[fresh] = book.amount[fresh]
            book.missed[fresh] = 0
            book.age[book.open & ~fresh] += 1
            if t % 3 == 0:  # behavioural scores are refreshed quarterly
                move = rng.choice([-1, 0, 1], len(book.id), p=[0.10, 0.78, 0.12])
                scored = np.where(book.missed > 0, np.maximum(book.grade + 1, 7), book.grade + move)
                healed = (book.missed == 0) & (book.grade >= 7) & (rng.random(len(book.id)) < 0.35)
                scored = np.where(healed, book.grade - 1, scored)
                book.grade = np.where(fresh, book.grade0, np.clip(scored, 1, GRADES))
            secured = book.product == "MTG"
            off = book.open & (
                (~secured & (book.missed >= 8) & (rng.random(len(book.id)) < 0.4))
                | (secured & (book.missed >= 15) & (rng.random(len(book.id)) < 0.12))
            )
            leaving = np.where(secured, 0.006, 0.011)
            repaid = book.open & ~off & ~fresh & (book.missed == 0)
            repaid &= (rng.random(len(book.id)) < leaving) | (book.age >= book.term)
            repaid |= book.open & ~off & ~fresh & (book.balance < 1)
            for kind, mask in (("WRITE_OFF", off), ("REPAID", repaid)):
                events.append(
                    pd.DataFrame(
                        {
                            "account_id": book.id[mask],
                            "event_month": month,
                            "event_type": kind,
                            "amount": np.round(book.balance[mask], 2),
                        }
                    )
                )
            book.open &= ~(off | repaid)
        on = book.open
        days = np.where(book.missed > 0, book.missed * 30 + rng.integers(0, 29, len(on)), 0)
        late = (book.missed == 0) & (rng.random(len(on)) < 0.02)
        days = np.where(late, rng.integers(1, 29, len(on)), days)
        snapshots.append(
            pd.DataFrame(
                {
                    "account_id": book.id[on],
                    "month_end": month,
                    "balance": np.round(book.balance[on], 2),
                    "credit_limit": book.limit[on],
                    "days_past_due": days[on].astype(float),
                    "grade": book.grade[on],
                    "months_on_book": book.age[on],
                    "load_seq": 1,
                }
            )
        )

    ledger = pd.concat(snapshots, ignore_index=True)
    first = months[0].to_period("M")
    opened = [
        (first + int(s) - int(a) if s == 0 else first + int(s))
        for s, a in zip(
            book.start, np.where(book.start == 0, _opening_age(ledger, book), 0), strict=True
        )
    ]
    accounts = pd.DataFrame(
        {
            "account_id": book.id,
            "brand": book.brand,
            "product": book.product,
            "region": book.region,
            "opened_month": pd.PeriodIndex(opened, freq="M").to_timestamp("M").normalize(),
            "term_months": np.where(book.is_card, 0, book.term),
            "original_balance": book.amount,
            "interest_rate": book.rate,
            "origination_grade": book.grade0,
        }
    )
    model, scenarios, overlays = _parameters()
    gl, items = _general_ledger(ledger, accounts, months)
    ledger = _make_untidy(ledger, rng)
    untidy = rng.random(len(accounts))
    accounts["brand"] = np.where(
        untidy < 0.02,
        accounts["brand"].str.lower(),
        np.where(untidy < 0.03, accounts["brand"] + " ", accounts["brand"]),
    )
    return Extracts(
        accounts=accounts,
        ledger=ledger,
        events=pd.concat(events, ignore_index=True),
        model_parameters=model,
        scenarios=scenarios,
        overlays=overlays,
        general_ledger=gl,
        reconciling_items=items,
    )


def _opening_age(ledger: pd.DataFrame, book: _Book) -> np.ndarray:
    first = ledger[ledger["month_end"] == ledger["month_end"].min()].set_index("account_id")
    return first["months_on_book"].reindex(book.id).fillna(0).to_numpy().astype(int)


def _general_ledger(
    ledger: pd.DataFrame, accounts: pd.DataFrame, months: pd.DatetimeIndex
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Finance's own totals. One month has a late posting that finance has documented."""
    joined = ledger.merge(accounts[["account_id", "brand", "product"]], on="account_id")
    gl = (
        joined.groupby(["month_end", "brand", "product"], as_index=False)["balance"]
        .sum()
        .rename(columns={"balance": "gl_balance"})
    )
    gl["gl_balance"] = gl["gl_balance"].round(2)
    late = (gl["month_end"] == months[25]) & (gl["brand"] == "COR") & (gl["product"] == "SME")
    gl.loc[late, "gl_balance"] += 1_250_000.00
    items = pd.DataFrame(
        [
            (
                months[25],
                "COR",
                "SME",
                1_250_000.00,
                "Facility drawn on 31 January, posted 2 February",
            )
        ],
        columns=["month_end", "brand", "product", "amount", "explanation"],
    )
    return gl, items


def _make_untidy(ledger: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Re-sent files, corrected rows, missing days past due and a few impossible rows."""
    n = len(ledger)
    resent = ledger.iloc[rng.choice(n, n // 150, replace=False)]
    wrong = rng.choice(n, n // 400, replace=False)
    corrections = ledger.iloc[wrong].copy()
    corrections["load_seq"] = 2  # the right values arrive in the second load
    ledger = ledger.copy()
    ledger.iloc[wrong, ledger.columns.get_loc("balance")] = np.round(
        ledger["balance"].to_numpy()[wrong] * rng.uniform(0.5, 1.5, len(wrong)), 2
    )
    resent = resent[~resent.index.isin(wrong)]
    current = ledger.index[(ledger["days_past_due"] == 0)]
    current = current[~current.isin(wrong)]
    blank = rng.choice(current, n // 300, replace=False)
    ledger.loc[blank, "days_past_due"] = np.nan  # the core system leaves zero blank at times
    bad = ledger.iloc[rng.choice(n, 25, replace=False)].copy()
    bad["account_id"] = [f"X{i:05d}" for i in range(25)]  # test accounts, not in the master
    negative = ledger.iloc[rng.choice(n, 15, replace=False)].copy()
    negative["balance"] = -1.0
    negative["load_seq"] = 0
    out = pd.concat([ledger, resent, corrections, bad, negative], ignore_index=True)
    return out.sample(frac=1, random_state=int(rng.integers(1 << 31))).reset_index(drop=True)
