import numpy as np
import pandas as pd
import pytest

from retention_uplift.cleaning import (
    AFTER_TREATMENT,
    OUTCOME,
    TREATMENT,
    DataError,
    check_experiment,
    clean,
    features,
    split,
)
from retention_uplift.generator import generate_agent_log, generate_pilot


def test_same_seed_gives_the_same_pilot():
    a, b = generate_pilot(2_000, 1), generate_pilot(2_000, 1)
    pd.testing.assert_frame_equal(a.raw, b.raw)
    assert not a.raw.equals(generate_pilot(2_000, 2).raw)


def test_truth_has_people_the_offer_helps_and_people_it_harms(pilot):
    effect = pilot.truth["stay_with"] - pilot.truth["stay_without"]
    assert (effect > 0.1).mean() > 0.03
    assert (effect < -0.02).mean() > 0.02
    assert pilot.truth[["stay_with", "stay_without"]].stack().between(0, 1).all()


def test_cleaning_fixes_every_planted_fault(pilot, table):
    assert len(table) == 20_000
    assert table["customer_id"].is_unique
    assert table["monthly_price"].max() < 500
    assert table["age"].max() <= 110
    assert table["region"].nunique() == 7


def test_cleaning_log_counts_what_was_done(pilot):
    _, log = clean(pilot.raw)
    frame = log.to_frame().set_index("check")["rows"]
    assert frame["exact repeats of a row"] == len(pilot.raw) - 20_000
    assert frame["price in pence"] == (pilot.raw.drop_duplicates()["monthly_price"] > 500).sum()


def test_nothing_recorded_after_the_offer_reaches_a_model(table):
    names = " ".join(features(table).columns)
    for column in (*AFTER_TREATMENT, TREATMENT, OUTCOME, "customer_id"):
        assert column not in names


def test_features_keep_their_order_when_a_category_is_absent(table):
    only_wales = table[table["region"] == "Wales"]
    assert list(features(only_wales).columns) == list(features(table).columns)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.drop(columns="tenure_months"), "columns missing"),
        (lambda d: d.assign(region="Atlantis"), "unknown region"),
        (lambda d: d.assign(offered=2), "must be 0 or 1"),
        (
            lambda d: pd.concat([d, d.head(1).assign(tenure_months=999)]),
            "share a customer id",
        ),
    ],
)
def test_unusable_exports_are_refused(pilot, change, message):
    with pytest.raises(DataError, match=message):
        clean(change(pilot.raw.head(500)))


def test_random_split_passes_the_experiment_check(table):
    check = check_experiment(table)
    assert check.ok
    assert check.offered + check.control == len(table)


@pytest.mark.parametrize("seed", range(5))
def test_small_random_pilots_are_not_rejected_by_chance(seed):
    assert check_experiment(clean(generate_pilot(1_500, seed).raw)[0]).ok


def test_lost_control_customers_are_noticed(table):
    broken = table[~((table[TREATMENT] == 0) & (table[OUTCOME] == 0))]
    assert not check_experiment(broken).ok


def test_agents_choosing_customers_is_noticed():
    log, _ = clean(generate_agent_log(5_000, 1).raw)
    check = check_experiment(log, expected_share=float(log[TREATMENT].mean()))
    assert not check.ok
    assert check.largest_imbalance > 0.2


def test_split_is_complete_disjoint_and_balanced(table):
    parts = split(table, 0.2, 0.3, seed=1)
    ids = [set(p["customer_id"]) for p in parts.values()]
    assert sum(map(len, ids)) == len(table) == len(set.union(*ids))
    assert len(parts["test"]) == pytest.approx(0.3 * len(table), abs=3)
    rates = [p.groupby(TREATMENT)[OUTCOME].mean().to_numpy() for p in parts.values()]
    assert np.ptp(np.array(rates), axis=0).max() < 0.002
