import numpy as np
import pandas as pd
import pytest

from tenant_satisfaction_survey.change import trial_effect
from tenant_satisfaction_survey.drivers import by_state, gains
from tenant_satisfaction_survey.model import cells, design, fit, poststratify
from tenant_satisfaction_survey.places import league, score_against, shortlist
from tenant_satisfaction_survey.world import YEARS


def test_the_reported_fall_is_wrong_and_the_adjusted_one_is_right(survey):
    truth, result = survey.world.truth["change"], survey.result
    assert result.raw_change.high < truth  # not merely unlucky: the interval misses
    assert result.weighted_change.high < truth
    assert result.adjusted_change.low < truth < result.adjusted_change.high
    assert abs(result.adjusted_change.value - truth) < 0.015


def test_the_steps_add_up_to_the_reported_change(survey):
    total = survey.result.steps["points"].sum()
    assert total == pytest.approx(survey.result.raw_change.value)


def test_the_trial_really_was_random(survey):
    trial = survey.data.invitations[survey.data.invitations["in_trial"]]
    homes = trial.merge(survey.data.homes, on=["home_id", "year"])
    share = homes.groupby("mode")["repair_state"].value_counts(normalize=True).unstack()
    assert (share.loc["online"] - share.loc["phone"]).abs().max() < 0.03
    assert homes["has_email"].all()


def test_the_trial_finds_the_online_penalty(survey):
    effect = trial_effect(survey.data.answers)
    assert effect.high < 0
    assert (
        survey.result.outside_trial_gap < effect.value
    )  # comparing without the split overstates it


def test_the_fit_is_at_the_top(survey):
    """The slope of the penalised likelihood is zero, checked without the code that found it."""
    model, answers = survey.result.model, survey.data.answers
    x = design(answers)
    p = 1 / (1 + np.exp(-(x @ model.coefficients)))
    slope = x.T @ (answers["satisfied"].to_numpy() - p)
    assert abs(slope[:3] - model.coefficients[:3] / 2.5**2).max() < 1e-5


def test_places_with_few_replies_are_pulled_in(survey):
    answers = survey.data.answers
    small = answers[answers["neighbourhood"] == "Lowfold"].head(6).assign(satisfied=0)
    rest = answers[answers["neighbourhood"] != "Lowfold"]
    model = fit(pd.concat([rest, small]))
    place, _ = model.named("place Lowfold")
    assert -1.5 < place < 0  # six unhappy people out of six do not make it 0% satisfied


def test_poststratification_is_the_average_over_every_home(survey):
    homes = survey.data.homes
    beta = survey.result.model.coefficients
    by_cells = poststratify(beta[None, :], cells(homes), ["year"])
    one_by_one = 1 / (1 + np.exp(-(design(homes, online=False) @ beta)))
    for year in YEARS:
        assert by_cells.loc[year, 0] == pytest.approx(one_by_one[homes["year"] == year].mean())


def test_asking_online_lowers_every_neighbourhood(survey):
    draws, kinds = survey.result.model.draws(200), cells(survey.data.homes)
    phone = poststratify(draws, kinds, ["neighbourhood"])
    online = poststratify(draws, kinds, ["neighbourhood"], online=True)
    assert (online.mean(axis=1) < phone.mean(axis=1)).all()


def test_the_league_table_admits_what_it_does_not_know(survey):
    table = league(survey.data, survey.result.model)
    assert table["chance_in_worst"].sum() == pytest.approx(3, abs=0.02)
    assert (table["rank_low"] <= table["rank_high"]).all()
    picks = shortlist(table)
    assert len(picks["simple"]) == 3 and len(picks["named"]) < 3
    marks = score_against(table, survey.world.truth["by_neighbourhood"].loc[YEARS[1]])
    assert marks["inside_interval"] >= 0.8


def test_better_repairs_never_hurt_and_both_beats_either(survey):
    lift = gains(survey.data, survey.result.model)
    assert (lift["low"] > 0).all()
    assert lift["gain"].iloc[2] == pytest.approx(lift["gain"].iloc[:2].sum(), rel=1e-6)
    states = by_state(survey.data, survey.result.model)
    assert states["satisfied"].idxmin() == "still open"
    assert states["homes"].sum() == len(survey.world.register)
