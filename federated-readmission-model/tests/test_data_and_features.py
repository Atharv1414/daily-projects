from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from federated_readmission.config import DataConfig
from federated_readmission.data import make_network
from federated_readmission.features import (
    FEATURE_NAMES,
    LIMIT,
    lace_style_score,
    to_labels,
    to_matrix,
)


def test_network_is_reproducible(network, config):
    again = make_network(config.data)
    pd.testing.assert_frame_equal(network.members[3].train, again.members[3].train)


def test_adding_a_trust_leaves_the_others_alone():
    small = make_network(DataConfig(seed=1, trusts=3, joiners=0, scale=0.1))
    large = make_network(DataConfig(seed=1, trusts=5, joiners=0, scale=0.1))
    pd.testing.assert_frame_equal(small.members[2].test, large.members[2].test)


def test_trusts_differ_and_readmission_rates_are_plausible():
    network = make_network(DataConfig(seed=2, scale=0.5))
    rates = [trust.train["readmitted"].mean() for trust in network.members]
    assert 0.08 < np.mean(rates) < 0.25
    assert max(rates) - min(rates) > 0.03


def test_splits_do_not_overlap(network):
    trust = network.members[0]
    sizes = len(trust.train), len(trust.validation), len(trust.test)
    assert sizes[0] > sizes[2] > sizes[1]
    assert sum(sizes) == round(14000 * 0.15)


@pytest.mark.parametrize("trusts, joiners", [(1, 0), (12, 9)])
def test_impossible_networks_are_refused(trusts, joiners):
    with pytest.raises(ValueError, match="trusts"):
        make_network(DataConfig(trusts=trusts, joiners=joiners))


def test_matrix_is_complete_and_bounded(network):
    x = to_matrix(network.members[0].train)
    assert x.shape[1] == len(FEATURE_NAMES)
    assert np.isfinite(x).all()
    assert np.abs(x).max() <= LIMIT


def test_a_gap_becomes_a_typical_value_and_a_flag(network):
    row = network.members[0].train.iloc[[0]].assign(sodium=np.nan)
    x = dict(zip(FEATURE_NAMES, to_matrix(row)[0], strict=True))
    assert x["sodium"] == 0
    assert x["sodium_missing"] == 1


def test_one_wild_value_cannot_escape_the_limit(network):
    row = network.members[0].train.iloc[[0]].assign(creatinine=1e9, medicines=5000.0)
    assert np.abs(to_matrix(row)).max() == LIMIT


def test_bad_frames_are_refused(network):
    frame = network.members[0].train.head(3)
    with pytest.raises(ValueError, match="albumin"):
        to_matrix(frame.drop(columns="albumin"))
    with pytest.raises(ValueError, match="gout"):
        to_matrix(frame.assign(diagnosis="gout"))
    with pytest.raises(ValueError, match="0 or 1"):
        to_labels(frame.assign(readmitted=2))


def test_points_score_by_hand():
    frame = pd.DataFrame(
        {"stay_days": [1, 7, 20], "comorbidities": [0, 3, 9], "ae_visits_6m": [0, 2, 11]}
    )
    assert lace_style_score(frame).tolist() == [4, 13, 19]
