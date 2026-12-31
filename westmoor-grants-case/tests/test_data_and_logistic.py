"""The generated charity, and the regression the case leans on."""

from __future__ import annotations

import numpy as np
import pytest

from westmoor_grants import data, logistic
from westmoor_grants.models import BidOutcome, CostCategory


@pytest.fixture(scope="module")
def world():
    bids, grants = data.generate_bids()
    costs = data.generate_costs(grants)
    return bids, grants, costs


def test_the_charity_is_reproducible(world):
    bids, grants, costs = world
    again_bids, again_grants = data.generate_bids()
    assert [bid.id for bid in bids] == [bid.id for bid in again_bids]
    assert [grant.awarded for grant in grants] == [grant.awarded for grant in again_grants]
    assert data.generate_costs(again_grants) == costs


def test_a_different_seed_gives_a_different_charity():
    bids, _ = data.generate_bids(seed=1)
    other, _ = data.generate_bids(seed=2)
    assert [bid.awarded for bid in bids] != [bid.awarded for bid in other]


def test_the_win_rate_is_in_the_range_a_small_charity_would_recognise(world):
    bids, _, _ = world
    submitted = [bid for bid in bids if bid.outcome is not BidOutcome.WITHDRAWN]
    rate = sum(bid.won for bid in submitted) / len(submitted)
    assert 0.15 < rate < 0.35, rate
    assert 0.02 < 1 - len(submitted) / len(bids) < 0.08  # a few withdrawals


def test_only_won_bids_turn_into_grants(world):
    bids, grants, _ = world
    won = {bid.id for bid in bids if bid.won}
    assert {grant.bid_id for grant in grants} == won
    assert len(grants) == len(won)


def test_funders_never_award_more_than_was_asked_for(world):
    bids, _, _ = world
    for bid in bids:
        assert bid.awarded <= bid.requested + 0.01
        if not bid.won:
            assert bid.awarded == 0.0


def test_a_grant_starts_after_its_bid_and_ends_after_it_starts(world):
    bids, grants, _ = world
    by_id = {bid.id: bid for bid in bids}
    for grant in grants:
        assert grant.starts >= by_id[grant.bid_id].submitted
        assert grant.ends > grant.starts


def test_every_grant_will_pay_for_sessions_and_some_will_not_pay_for_staff(world):
    _, grants, _ = world
    assert all(CostCategory.SESSIONS in grant.eligible_categories for grant in grants)
    staff = [CostCategory.STAFF in grant.eligible_categories for grant in grants]
    assert 0.4 < sum(staff) / len(staff) < 0.85, "staff should be fundable, but not by everyone"


def test_overheads_are_only_eligible_where_there_is_an_allowance(world):
    _, grants, _ = world
    for grant in grants:
        if CostCategory.OVERHEADS in grant.eligible_categories:
            assert grant.overhead_cap > 0
            assert grant.overhead_allowance == round(grant.awarded * grant.overhead_cap, 2)


def test_the_ledger_covers_every_month_with_positive_amounts(world):
    _, grants, costs = world
    assert all(line.amount > 0 for line in costs)
    months = {line.month for line in costs}
    assert len(months) == 48
    assert min(months) == data.START


def test_core_costs_carry_no_session_delivery(world):
    _, _, costs = world
    core = [line for line in costs if line.project == "Core"]
    assert core
    assert all(line.category is not CostCategory.SESSIONS for line in core)


def test_the_headline_figures_add_up(world):
    bids, grants, costs = world
    headline = data.summarise(bids, grants, costs)
    assert headline["bids"] == len(bids)
    assert headline["won"] == sum(bid.won for bid in bids)
    assert headline["awarded"] == pytest.approx(sum(grant.awarded for grant in grants), abs=0.01)
    assert headline["officer_days_on_losses"] < headline["officer_days"]
    assert 1_000_000 < headline["awarded"] / 4 < 2_500_000, (
        "about £1-2m of restricted income a year"
    )


def test_the_fundraising_team_is_the_size_it_says_it_is(world):
    bids, _, _ = world
    days_per_year = sum(bid.officer_days for bid in bids) / 4
    assert 150 < days_per_year < 500, "1.6 FTE is roughly 370 working days"


# --- the regression ---------------------------------------------------------


def _synthetic(seed: int = 3, rows: int = 4000) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    truth = np.array([-1.0, 0.8, -0.5])
    design = np.column_stack([np.ones(rows), rng.normal(size=rows), rng.normal(size=rows)])
    probability = 1 / (1 + np.exp(-design @ truth))
    outcome = (rng.random(rows) < probability).astype(float)
    return design, outcome, truth


def test_the_fit_recovers_coefficients_it_was_given():
    design, outcome, truth = _synthetic()
    result = logistic.fit(design, outcome, ("intercept", "a", "b"))
    assert result.converged
    assert np.allclose(result.coefficients, truth, atol=0.12)
    assert result.iterations < 20


def test_standard_errors_shrink_as_the_sample_grows():
    small = logistic.fit(*_synthetic(rows=400)[:2], ("intercept", "a", "b"))
    large = logistic.fit(*_synthetic(rows=8000)[:2], ("intercept", "a", "b"))
    assert np.all(large.standard_errors < small.standard_errors)


def test_confidence_intervals_bracket_the_odds_ratios():
    design, outcome, _ = _synthetic()
    result = logistic.fit(design, outcome, ("intercept", "a", "b"))
    intervals = result.odds_ratio_interval()
    for index in range(3):
        assert intervals[index][0] < result.odds_ratios[index] < intervals[index][1]
    assert np.all(result.p_values() >= 0)
    assert result.p_values()[1] < 0.01  # a real effect should be detected
    assert 0 < result.mcfadden_r2 < 1


def test_a_separating_column_does_not_blow_up():
    """A column that predicts the outcome perfectly would send a coefficient to
    infinity without the ridge term; this asserts it stays finite and usable."""
    rows = 300
    outcome = np.repeat([0.0, 1.0], rows // 2)
    design = np.column_stack([np.ones(rows), outcome])
    result = logistic.fit(design, outcome, ("intercept", "perfect"))
    assert np.all(np.isfinite(result.coefficients))
    assert result.coefficients[1] > 3


@pytest.mark.parametrize(
    ("design", "outcome", "names", "message"),
    [
        (np.ones(5), np.zeros(5), ("a",), "two-dimensional"),
        (np.ones((5, 1)), np.zeros(4), ("a",), "same number of rows"),
        (np.ones((5, 2)), np.zeros(5), ("a",), "one name per column"),
        (np.ones((5, 1)), np.full(5, 2.0), ("a",), "zero or one"),
    ],
)
def test_bad_input_is_refused(design, outcome, names, message):
    with pytest.raises(ValueError, match=message):
        logistic.fit(design, outcome, names)


def test_auc_is_one_for_a_perfect_ranking_and_a_half_for_a_coin():
    outcome = np.array([0.0, 0, 1, 1])
    assert logistic.auc(np.array([0.1, 0.2, 0.8, 0.9]), outcome) == 1.0
    assert logistic.auc(np.array([0.9, 0.8, 0.2, 0.1]), outcome) == 0.0
    assert logistic.auc(np.array([0.5, 0.5, 0.5, 0.5]), outcome) == 0.5


def test_auc_is_nan_when_one_class_is_missing():
    assert np.isnan(logistic.auc(np.array([0.3, 0.6]), np.array([1.0, 1.0])))


def test_calibration_bins_cover_every_observation():
    rng = np.random.default_rng(5)
    scores = rng.random(97)
    outcome = (rng.random(97) < scores).astype(float)
    table = logistic.calibration_table(scores, outcome, bins=5)
    assert sum(row["bids"] for row in table) == 97
    assert [row["bin"] for row in table] == [1, 2, 3, 4, 5]
    assert table[0]["predicted"] < table[-1]["predicted"]
