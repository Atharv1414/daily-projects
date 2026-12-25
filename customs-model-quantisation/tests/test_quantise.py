import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from customs_model_quantisation.packed import Packed, pack, unpack
from customs_model_quantisation.quantise import BITS, Scheme, gptq, round_to_nearest


def related_inputs(columns: int, count: int = 400, seed: int = 0) -> np.ndarray:
    """Inputs that move together, as real activations do."""
    rng = np.random.default_rng(seed)
    return rng.normal(size=(count, 6)) @ rng.normal(size=(6, columns)) + 0.1 * rng.normal(
        size=(count, columns)
    )


@settings(max_examples=60, deadline=None)
@given(st.sampled_from(BITS), st.integers(0, 300), st.integers(0, 2**32 - 1))
def test_packing_loses_nothing(bits, count, seed):
    levels = np.random.default_rng(seed).integers(0, 2**bits, count).astype(np.uint8)
    packed = pack(levels, bits)
    assert packed.size == -(-count * bits // 8)
    np.testing.assert_array_equal(unpack(packed, bits, count), levels)


def test_a_level_that_does_not_fit_is_refused():
    with pytest.raises(ValueError, match="does not fit"):
        pack(np.array([8], np.uint8), 3)


@settings(max_examples=40, deadline=None)
@given(st.sampled_from(BITS), st.sampled_from([8, 32, None]), st.integers(0, 10_000))
def test_rounding_is_never_out_by_more_than_one_step(bits, group, seed):
    weight = np.random.default_rng(seed).normal(0, 0.1, (5, 48)).astype(np.float32)
    levels = round_to_nearest(weight, Scheme(bits, group))
    columns = np.arange(48) // (group or 48)
    # Half a step for the weight, up to half for the zero point, and a little for the 16-bit scale.
    assert (np.abs(levels.weights() - weight) <= levels.scale[:, columns] * 1.05 + 1e-6).all()


def test_zero_stays_exactly_zero():
    weight = np.random.default_rng(1).normal(size=(4, 32)).astype(np.float32)
    weight[:, ::5] = 0
    assert (round_to_nearest(weight, Scheme(3)).weights()[:, ::5] == 0).all()


def test_all_zero_and_one_sided_groups_are_handled():
    assert (round_to_nearest(np.zeros((2, 32)), Scheme(4)).weights() == 0).all()
    positive = np.linspace(1, 2, 32)[None]
    assert np.abs(round_to_nearest(positive, Scheme(8)).weights() - positive).max() < 0.01


def test_smaller_groups_fit_better():
    weight = np.random.default_rng(2).standard_t(3, (16, 128))
    errors = [
        ((round_to_nearest(weight, Scheme(4, g)).weights() - weight) ** 2).sum()
        for g in (None, 64, 16)
    ]
    assert errors[0] > errors[1] > errors[2]


def test_fitting_the_range_lowers_the_weight_error():
    weight = np.random.default_rng(3).standard_t(3, (16, 128))
    plain, fitted = (
        ((round_to_nearest(weight, Scheme(3, 32, fit)).weights() - weight) ** 2).sum()
        for fit in (False, True)
    )
    assert fitted < plain


@pytest.mark.parametrize("bits", [2, 3, 4])
def test_gptq_keeps_the_output_closer_but_not_the_weights(bits):
    weight = np.random.default_rng(4).normal(size=(24, 64))
    x = related_inputs(64)
    near = round_to_nearest(weight, Scheme(bits)).weights()
    smart = gptq(weight, x.T @ x, Scheme(bits)).weights()

    def output_error(w):
        return ((x @ (w - weight).T) ** 2).sum()

    assert output_error(smart) < 0.5 * output_error(near)
    assert ((smart - weight) ** 2).sum() > ((near - weight) ** 2).sum()


def test_gptq_with_unrelated_inputs_is_plain_rounding():
    weight = np.random.default_rng(5).normal(size=(8, 64))
    scheme = Scheme(4)
    np.testing.assert_array_equal(
        gptq(weight, np.eye(64), scheme).q, round_to_nearest(weight, scheme).q
    )


def test_gptq_matches_the_textbook_update():
    """The slow definition: after each column, solve again for the best change to those left."""
    rng = np.random.default_rng(6)
    weight, x = rng.normal(size=(3, 12)), related_inputs(12, 60, 6)
    h = x.T @ x
    h[np.diag_indices(12)] += 0.01 * np.mean(np.diag(h))
    result = gptq(weight, x.T @ x, Scheme(3, 12))

    w = weight.copy()
    for i in range(12):
        fixed = (result.q[:, i] - result.zero[:, 0]) * result.scale[:, 0]
        nearest = np.clip(np.round(w[:, i] / result.scale[:, 0] + result.zero[:, 0]), 0, 7)
        np.testing.assert_array_equal(result.q[:, i], nearest)
        error = w[:, i] - fixed
        w[:, i] = fixed
        if i < 11:
            rest = slice(i + 1, None)
            w[:, rest] += np.outer(error, np.linalg.solve(h[rest, rest], h[rest, i]))
    np.testing.assert_allclose(w, result.weights(), atol=1e-6)


def test_inputs_that_are_never_used_do_no_harm():
    x = related_inputs(32)
    x[:, 3] = 0
    weight = np.random.default_rng(7).normal(size=(4, 32))
    back = gptq(weight, x.T @ x, Scheme(4)).weights()
    assert np.isfinite(back).all()
    assert (back[:, 3] == 0).all()


@pytest.mark.parametrize("make", [lambda: Scheme(7), lambda: Scheme(4, 0)])
def test_impossible_schemes_are_refused(make):
    with pytest.raises(ValueError):
        make()


def test_gptq_refuses_statistics_from_another_matrix():
    with pytest.raises(ValueError, match="different matrix"):
        gptq(np.ones((2, 8)), np.eye(9), Scheme(4))


@pytest.mark.parametrize("bits", [2, 3, 4, 8])
def test_a_packed_layer_computes_the_same_both_ways(bits):
    rng = np.random.default_rng(8)
    levels = round_to_nearest(rng.normal(size=(24, 40)), Scheme(bits))
    x = rng.normal(size=(3, 40)).astype(np.float32)
    want = x @ levels.weights().T
    for keep in (True, False):
        np.testing.assert_allclose(Packed.from_levels(levels, keep)(x), want, rtol=1e-6)


def test_size_counts_the_scales_too():
    levels = round_to_nearest(np.random.default_rng(9).normal(size=(64, 64)), Scheme(4))
    # 4 bits, plus 24 bits of scale and zero point for every 32 weights.
    assert Packed.from_levels(levels).bits_per_weight == pytest.approx(4.75)
