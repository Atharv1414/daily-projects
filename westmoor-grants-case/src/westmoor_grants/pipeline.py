"""Which bids are worth writing.

The charity writes about 230 bids a year and wins roughly a quarter of them. A
fundraising officer's day costs money whether the bid lands or not, so the question
is not "how do we win more" but "which bids should we not write, and which deserve
more time than they get".
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import logistic
from .data import FUNDER_BY_ID
from .models import Bid, BidOutcome

FEATURES = (
    "intercept",
    "relationship_years",
    "prior_awards_sqrt",
    "co_designed",
    "match_funding",
    "deadline_days_spare",
    "ask_vs_typical",
    "is_lottery",
    "is_local_authority",
)


def to_frame(bids: list[Bid]) -> pd.DataFrame:
    """Bids as a tidy table, withdrawals kept and flagged rather than quietly dropped."""
    rows = []
    for bid in bids:
        funder = FUNDER_BY_ID[bid.funder_id]
        rows.append(
            {
                "bid_id": bid.id,
                "funder_id": bid.funder_id,
                "funder": funder.name,
                "funder_kind": funder.kind,
                "theme": bid.theme,
                "submitted": pd.Timestamp(bid.submitted),
                "financial_year": _financial_year(bid.submitted.year, bid.submitted.month),
                "requested": bid.requested,
                "awarded": bid.awarded,
                "officer_days": bid.officer_days,
                "outcome": str(bid.outcome),
                "won": int(bid.won),
                "withdrawn": int(bid.outcome is BidOutcome.WITHDRAWN),
                "relationship_years": bid.relationship_years,
                "prior_awards": bid.prior_awards,
                "co_designed": int(bid.co_designed_with_funder),
                "match_funding": int(bid.match_funding),
                "deadline_days_spare": bid.deadline_days_spare,
                "ask_vs_typical": bid.requested / funder.typical_award,
            }
        )
    return pd.DataFrame(rows)


def _financial_year(year: int, month: int) -> str:
    start = year if month >= 4 else year - 1
    return f"{start}/{str(start + 1)[-2:]}"


def design_matrix(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Features for the model, built only from what is known before submitting."""
    live = frame[frame["withdrawn"] == 0]
    design = np.column_stack(
        [
            np.ones(len(live)),
            live["relationship_years"].to_numpy(),
            np.sqrt(live["prior_awards"].to_numpy()),
            live["co_designed"].to_numpy(),
            live["match_funding"].to_numpy(),
            live["deadline_days_spare"].to_numpy(),
            np.log1p(live["ask_vs_typical"].to_numpy()),
            (live["funder_kind"] == "lottery").astype(float).to_numpy(),
            (live["funder_kind"] == "local authority").astype(float).to_numpy(),
        ]
    )
    return design, live["won"].to_numpy().astype(float)


@dataclass(frozen=True)
class TriageResult:
    """What a decision rule would have done, scored against what actually happened."""

    rule: str
    bids_written: int
    bids_dropped: int
    officer_days: float
    officer_days_saved: float
    awards_won: float
    awards_lost_by_dropping: float
    win_rate: float
    award_per_officer_day: float


def split_by_time(
    frame: pd.DataFrame, holdout_months: int = 12
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train on the past, test on the future.

    A random split would be indefensible here: the charity will use the model on next
    year's bids, so it has to be scored on a year it has never seen.
    """
    live = frame[frame["withdrawn"] == 0].sort_values("submitted")
    cutoff = live["submitted"].max() - pd.DateOffset(months=holdout_months)
    return (live[live["submitted"] <= cutoff].copy(), live[live["submitted"] > cutoff].copy())


def fit_model(train: pd.DataFrame) -> logistic.FitResult:
    design, outcome = design_matrix(train)
    return logistic.fit(design, outcome, FEATURES)


def score(model: logistic.FitResult, frame: pd.DataFrame) -> np.ndarray:
    design, _ = design_matrix(frame)
    return model.predict(design)


def expected_value_rule(
    frame: pd.DataFrame,
    probabilities: np.ndarray,
    *,
    day_cost: float = 215.0,
    threshold: float = 1.0,
) -> TriageResult:
    """Write a bid when its expected award beats the cost of writing it.

    `threshold` is the ratio of expected award to officer cost a bid must clear. One
    means "break even"; the charity's trustees asked for the effect of being stricter.
    """
    expected_award = probabilities * frame["requested"].to_numpy() * 0.78  # funders trim the ask
    cost = frame["officer_days"].to_numpy() * day_cost
    write = expected_award >= threshold * cost

    written = frame[write]
    dropped = frame[~write]
    officer_days = float(written["officer_days"].sum())
    return TriageResult(
        rule=f"expected award >= {threshold:g} x cost of writing",
        bids_written=int(write.sum()),
        bids_dropped=int((~write).sum()),
        officer_days=round(officer_days, 1),
        officer_days_saved=round(float(dropped["officer_days"].sum()), 1),
        awards_won=round(float(written["awarded"].sum()), 2),
        awards_lost_by_dropping=round(float(dropped["awarded"].sum()), 2),
        win_rate=round(float(written["won"].mean()) if len(written) else 0.0, 4),
        award_per_officer_day=round(
            float(written["awarded"].sum()) / officer_days if officer_days else 0.0, 2
        ),
    )


def baseline_rule(frame: pd.DataFrame) -> TriageResult:
    """What happens now: every bid that can be written is written."""
    officer_days = float(frame["officer_days"].sum())
    return TriageResult(
        rule="write everything (today)",
        bids_written=len(frame),
        bids_dropped=0,
        officer_days=round(officer_days, 1),
        officer_days_saved=0.0,
        awards_won=round(float(frame["awarded"].sum()), 2),
        awards_lost_by_dropping=0.0,
        win_rate=round(float(frame["won"].mean()), 4),
        award_per_officer_day=round(float(frame["awarded"].sum()) / officer_days, 2),
    )


def officer_days_rule(
    frame: pd.DataFrame, probabilities: np.ndarray, budget_days: float
) -> TriageResult:
    """A fixed budget of officer time, spent on the best expected value per day.

    This is the rule the business case recommends, because the charity cannot hire
    its way out of the problem: the fundraising team is 1.6 full-time equivalents.
    """
    expected_award = probabilities * frame["requested"].to_numpy() * 0.78
    value_per_day = expected_award / np.maximum(frame["officer_days"].to_numpy(), 0.1)
    order = np.argsort(-value_per_day)
    days = frame["officer_days"].to_numpy()
    spent = 0.0
    chosen = np.zeros(len(frame), dtype=bool)
    for index in order:
        if spent + days[index] <= budget_days:
            chosen[index] = True
            spent += days[index]

    written = frame[chosen]
    dropped = frame[~chosen]
    return TriageResult(
        rule=f"best value per day within {budget_days:g} officer days",
        bids_written=int(chosen.sum()),
        bids_dropped=int((~chosen).sum()),
        officer_days=round(spent, 1),
        officer_days_saved=round(float(dropped["officer_days"].sum()), 1),
        awards_won=round(float(written["awarded"].sum()), 2),
        awards_lost_by_dropping=round(float(dropped["awarded"].sum()), 2),
        win_rate=round(float(written["won"].mean()) if len(written) else 0.0, 4),
        award_per_officer_day=round(float(written["awarded"].sum()) / spent if spent else 0.0, 2),
    )


def evaluate(
    model: logistic.FitResult, test: pd.DataFrame, *, budget_fraction: float = 0.7
) -> dict:
    """Everything the business case needs about the bid half of the problem."""
    probabilities = score(model, test)
    baseline = baseline_rule(test)
    budget = baseline.officer_days * budget_fraction
    return {
        "auc": round(logistic.auc(probabilities, test["won"].to_numpy().astype(float)), 4),
        "calibration": logistic.calibration_table(
            probabilities, test["won"].to_numpy().astype(float)
        ),
        "baseline": baseline,
        "break_even": expected_value_rule(test, probabilities),
        "strict": expected_value_rule(test, probabilities, threshold=2.0),
        "budgeted": officer_days_rule(test, probabilities, budget),
        "test_bids": len(test),
        "budget_days": round(budget, 1),
    }
