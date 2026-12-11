import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from lettings_repair_dpo.dpo_math import dpo_loss, implicit_reward, log_softmax, sequence_logprob
from lettings_repair_dpo.stats import paired_bootstrap, rate, wilson
from lettings_repair_dpo.tokenizer import Tokenizer

WORDS = st.sampled_from(["the", "tap", "is", "dripping", ".", "dear", "amira", ","])


def test_tokenizer_round_trip_and_unknowns():
    tok = Tokenizer.fit(["the tap is dripping .", "dear amira ,"])
    ids, start = tok.pair("the tap is dripping .", "dear amira ,")
    assert ids[0] == tok.bos and ids[start - 1] == tok.sep and ids[-1] == tok.eos
    assert tok.decode(ids[start:]) == "dear amira ,"
    assert tok.encode("the boiler")[1] == tok.unk
    assert tok.unknown_rate("the boiler") == 0.5
    assert Tokenizer.from_json(tok.to_json()).vocab == tok.vocab


@given(st.lists(WORDS, min_size=1, max_size=20))
def test_known_text_always_round_trips(words):
    tok = Tokenizer.fit(["the tap is dripping . dear amira ,"])
    text = " ".join(words)
    assert tok.decode(tok.encode(text)) == text


def test_log_softmax_normalises():
    x = np.random.default_rng(0).normal(size=(3, 5, 7))
    assert np.allclose(np.exp(log_softmax(x)).sum(-1), 1.0)


def test_sequence_logprob_sums_only_masked_positions():
    logits = np.zeros((1, 3, 4))  # uniform: each token has log(1/4)
    targets = np.array([[1, 2, 3]])
    mask = np.array([[0, 1, 1]])
    assert sequence_logprob(logits, targets, mask)[0] == pytest.approx(2 * np.log(0.25))


def test_dpo_loss_is_log2_when_policy_equals_reference():
    p = np.array([-10.0, -3.0])
    loss, margin = dpo_loss(p, p - 1, p, p - 1, beta=0.1)
    assert loss == pytest.approx(np.log(2))
    assert np.allclose(margin, 0)


@given(st.floats(-20, 20), st.floats(0.01, 1.0))
def test_dpo_loss_falls_as_the_chosen_reply_gains_probability(shift, beta):
    base, _ = dpo_loss(np.array([0.0]), np.array([0.0]), np.array([0.0]), np.array([0.0]), beta)
    moved, margin = dpo_loss(
        np.array([abs(shift) + 0.1]), np.array([0.0]), np.array([0.0]), np.array([0.0]), beta
    )
    assert moved < base and margin[0] > 0


def test_implicit_reward_scales_with_beta():
    assert implicit_reward(np.array([-1.0]), np.array([-3.0]), 0.5)[0] == pytest.approx(1.0)


def test_paired_bootstrap_brackets_the_true_difference():
    a = [True] * 60 + [False] * 40
    b = [True] * 90 + [False] * 10
    mean, lo, hi = paired_bootstrap(a, b, seed=1)
    assert mean == pytest.approx(0.3)
    assert lo < 0.3 < hi and lo > 0
    with pytest.raises(ValueError):
        paired_bootstrap([True], [True, False])


def test_wilson_interval_and_rate():
    lo, hi = wilson(50, 100)
    assert lo < 0.5 < hi and hi - lo < 0.2
    assert wilson(0, 0) == (0.0, 1.0)
    assert rate([True, False, True, True]) == 0.75
