"""The bid triage, the money case, and the whole thing end to end."""

from __future__ import annotations

import numpy as np
import pytest

from westmoor_grants import data, finance, pipeline, report
from westmoor_grants.finance import Assumptions


@pytest.fixture(scope="module")
def frame():
    bids, _ = data.generate_bids()
    return pipeline.to_frame(bids)


@pytest.fixture(scope="module")
def fitted(frame):
    train, test = pipeline.split_by_time(frame)
    model = pipeline.fit_model(train)
    return model, train, test


# --- bid triage -------------------------------------------------------------


def test_the_split_trains_on_the_past_and_tests_on_the_future(fitted):
    _, train, test = fitted
    assert train["submitted"].max() <= test["submitted"].min()
    assert len(test) > 150
    assert train["withdrawn"].sum() == 0, "withdrawn bids are not outcomes to predict"


def test_the_model_ranks_the_held_out_year_better_than_chance(fitted):
    model, _, test = fitted
    results = pipeline.evaluate(model, test)
    assert results["auc"] > 0.62
    assert model.converged
    first, last = results["calibration"][0], results["calibration"][-1]
    assert first["observed"] < last["observed"], "the ranking should separate the bins"


def test_the_model_finds_the_levers_the_team_can_pull(fitted):
    model, _, _ = fitted
    odds = dict(zip(model.names, model.odds_ratios, strict=True))
    assert odds["co_designed"] > 1.2, "talking to the funder first should help"
    assert odds["match_funding"] > 1.0
    assert odds["ask_vs_typical"] < 1.0, "asking for far more than usual should hurt"


def test_writing_everything_is_the_baseline(fitted):
    _, _, test = fitted
    baseline = pipeline.baseline_rule(test)
    assert baseline.bids_written == len(test)
    assert baseline.bids_dropped == 0
    assert baseline.officer_days_saved == 0.0
    assert baseline.awards_won == pytest.approx(test["awarded"].sum(), abs=0.01)


def test_a_stricter_rule_writes_fewer_bids(fitted):
    model, _, test = fitted
    probabilities = pipeline.score(model, test)
    lenient = pipeline.expected_value_rule(test, probabilities, threshold=1.0)
    strict = pipeline.expected_value_rule(test, probabilities, threshold=2.0)
    assert strict.bids_written <= lenient.bids_written
    assert strict.officer_days_saved >= lenient.officer_days_saved


def test_a_budget_rule_stays_inside_its_budget(fitted):
    model, _, test = fitted
    probabilities = pipeline.score(model, test)
    budget = 120.0
    result = pipeline.officer_days_rule(test, probabilities, budget)
    assert result.officer_days <= budget + 1e-9
    assert result.bids_written + result.bids_dropped == len(test)


def test_triage_raises_the_award_won_per_officer_day(fitted):
    model, _, test = fitted
    results = pipeline.evaluate(model, test)
    assert results["budgeted"].award_per_officer_day > results["baseline"].award_per_officer_day
    assert results["budgeted"].officer_days < results["baseline"].officer_days
    # And it is honest about what it costs: dropping bids drops some winners.
    assert results["budgeted"].awards_lost_by_dropping > 0


def test_the_frame_keeps_withdrawals_and_labels_financial_years(frame):
    assert frame["withdrawn"].sum() > 0
    assert frame.loc[frame["withdrawn"] == 1, "awarded"].sum() == 0
    assert set(frame["financial_year"]).issuperset({"2023/24", "2024/25"})


# --- the money --------------------------------------------------------------


def test_npv_discounts_at_the_green_book_rate():
    assert finance.npv((0.0, 100.0)) == pytest.approx(100 / 1.035, abs=0.01)
    assert finance.npv((-100.0, 100.0), rate=0.0) == 0.0


def test_a_project_that_never_pays_back_says_so():
    flows = (-50_000.0, -1_000.0, -1_000.0)
    assert finance.irr(flows) is None
    assert finance.payback(flows) is None


def test_irr_is_found_when_there_is_one():
    flows = (-1_000.0, 600.0, 600.0)
    rate = finance.irr(flows)
    assert rate is not None
    assert finance.npv(flows, rate) == pytest.approx(0, abs=1.0)


def test_payback_lands_inside_the_right_year():
    flows = (-1_000.0, 400.0, 400.0, 400.0)
    years = finance.payback(flows)
    assert years is not None
    assert 2 < years < 3


def test_cash_flows_follow_the_adoption_ramp():
    assumptions = Assumptions(
        recovery_rate_uplift=0.1,
        annual_restricted_income=100_000,
        build_cost=5_000,
        annual_cost=1_000,
        adoption=(0.5, 1.0, 1.0, 1.0, 1.0),
    )
    flows = finance.cash_flows(assumptions)
    assert len(flows) == 6
    assert flows[0] == -5_000
    assert flows[1] == pytest.approx(10_000 * 0.5 - 1_000)
    assert flows[2] == pytest.approx(10_000 - 1_000)


def test_doing_nothing_costs_nothing_and_earns_nothing():
    options = finance.build_options(
        recovery_uplift=0.05, officer_days_saved=80, restricted_income=1_500_000
    )
    assert [option.name for option in options][0] == "Do nothing"
    do_nothing = finance.appraise(options[0])
    assert do_nothing.npv == 0
    assert do_nothing.annual_benefit_steady_state == 0


def test_the_options_are_ordered_the_way_the_evidence_says():
    options = finance.build_options(
        recovery_uplift=0.08, officer_days_saved=90, restricted_income=1_400_000
    )
    appraisals = {option.name: finance.appraise(option) for option in options}
    assert appraisals["Allocation tool only"].npv > appraisals["Do nothing"].npv
    assert appraisals["Both, plus a part-time funding officer"].annual_benefit_steady_state > (
        appraisals["Allocation tool only"].annual_benefit_steady_state
    )


def test_the_tornado_names_the_drivers_in_order_of_influence():
    option = finance.build_options(
        recovery_uplift=0.08, officer_days_saved=90, restricted_income=1_400_000
    )[3]
    rows = finance.tornado(option)
    assert rows
    assert [row["swing"] for row in rows] == sorted((row["swing"] for row in rows), reverse=True)
    assert rows[0]["driver"] in {"recovery_rate_uplift", "officer_days_saved", "annual_cost"}
    assert all(row["low"] != row["high"] for row in rows)


def test_the_monte_carlo_is_reproducible_and_ordered():
    option = finance.build_options(
        recovery_uplift=0.08, officer_days_saved=90, restricted_income=1_400_000
    )[3]
    first = finance.monte_carlo(option, runs=600, seed=4)
    second = finance.monte_carlo(option, runs=600, seed=4)
    assert first["p50"] == second["p50"]
    assert first["p10"] < first["p50"] < first["p90"]
    assert 0 <= first["probability_positive"] <= 1
    assert first["samples"].shape == (600,)


def test_the_simulation_is_more_cautious_than_the_point_estimate():
    """The Monte Carlo haircuts the recovery rate on purpose: a modelled claim is an
    upper bound on an accepted claim."""
    option = finance.build_options(
        recovery_uplift=0.08, officer_days_saved=90, restricted_income=1_400_000
    )[2]
    point = finance.appraise(option).npv
    assert finance.monte_carlo(option, runs=800, seed=9)["p50"] < point


# --- end to end -------------------------------------------------------------


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    output = tmp_path_factory.mktemp("reports")
    return report.run(output, monte_carlo_runs=400), output


def test_the_case_writes_a_paper_and_its_charts(built):
    summary, output = built
    findings = (output / "findings.md").read_text(encoding="utf-8")
    assert "Executive summary" in findings
    assert summary["recommended"] in findings
    for name in summary["charts"]:
        assert (output / name).exists()
    assert len(summary["charts"]) == 8


def test_the_numbers_in_the_paper_are_the_numbers_from_the_analysis(built):
    summary, _ = built
    today = summary["allocation"]["earliest expiry (today)"]["claimed"]
    best = summary["allocation"]["optimal (flow)"]["claimed"]
    assert summary["recovery_gap"] == pytest.approx(best - today, abs=0.01)
    assert best >= today
    assert summary["recovery_uplift"] > 0


def test_the_recommendation_is_the_option_with_the_highest_npv(built):
    summary, _ = built
    best = max(summary["appraisals"], key=lambda appraisal: appraisal["npv"])
    assert summary["recommended"] == best["option"]
    assert best["npv"] > 0


def test_the_optimiser_leaves_less_money_with_funders_than_the_rule_in_use(built):
    summary, _ = built
    assert (
        summary["allocation"]["optimal (flow)"]["expired_funding"]
        < summary["allocation"]["earliest expiry (today)"]["expired_funding"]
    )


def test_the_whole_run_is_reproducible(tmp_path):
    first = report.run(tmp_path / "a", monte_carlo_runs=200)
    second = report.run(tmp_path / "b", monte_carlo_runs=200)
    assert first["recovery_gap"] == second["recovery_gap"]
    assert first["model"]["auc"] == second["model"]["auc"]
    assert first["risk"]["p50"] == second["risk"]["p50"]


def test_the_model_coefficients_are_finite_and_named(built):
    summary, _ = built
    coefficients = summary["model"]["coefficients"]
    assert set(coefficients) == set(pipeline.FEATURES)
    assert all(np.isfinite(value) for value in coefficients.values())
