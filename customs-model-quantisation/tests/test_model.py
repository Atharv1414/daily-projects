import json
import os
import subprocess
import sys

import numpy as np
import pytest
from conftest import ARTIFACTS

from customs_model_quantisation import store
from customs_model_quantisation.cli import main
from customs_model_quantisation.compress import (
    Recipe,
    answer_chances,
    answer_loss,
    compress,
    drift,
    grams,
    mixed_recipe,
)
from customs_model_quantisation.data import MESSY, Line, make_lines
from customs_model_quantisation.evaluate import (
    Answers,
    ask,
    calibration_gap,
    difference,
    score,
    threshold_for,
)
from customs_model_quantisation.guard import OTHER_GOODS, names_known_goods
from customs_model_quantisation.model import Model
from customs_model_quantisation.packed import Packed
from customs_model_quantisation.quantise import Scheme
from customs_model_quantisation.vocab import prompts, sequences

LINES = make_lines(24, 5)


def test_reading_letter_by_letter_gives_the_same_as_all_at_once(tiny):
    tokens = sequences(LINES[:3])
    whole, _ = tiny.forward(tokens)
    first, cache = tiny.forward(tokens[:, :50])
    parts = [first]
    for i in range(50, tokens.shape[1]):
        logits, cache = tiny.forward(tokens[:, i : i + 1], cache)
        parts.append(logits)
    np.testing.assert_allclose(np.concatenate(parts, 1), whole, atol=1e-4)


def test_later_letters_cannot_change_earlier_answers(tiny):
    tokens = sequences(LINES[:2])
    changed = tokens.copy()
    changed[:, 60:] = 5
    np.testing.assert_allclose(
        tiny.forward(tokens)[0][:, :60], tiny.forward(changed)[0][:, :60], atol=1e-5
    )


def test_too_long_an_input_is_refused(tiny):
    with pytest.raises(ValueError, match="at most"):
        tiny.forward(np.zeros((1, 200), dtype=int))


def test_a_missing_matrix_is_reported(tiny):
    linears = dict(tiny.linears)
    del linears["b1.fc2"]
    with pytest.raises(ValueError, match="b1.fc2"):
        Model(tiny.config, tiny.small, linears)


def test_padding_is_left_out_of_the_statistics(tiny):
    tokens = sequences(LINES[:4])
    seen = {}
    tiny.forward(tokens, observe=lambda name, x: seen.setdefault(name, x))
    rows = seen["b0.qkv"][tokens != 0].astype(np.float64)
    np.testing.assert_allclose(grams(tiny, tokens, {"b0.qkv"})["b0.qkv"], rows.T @ rows)


@pytest.mark.parametrize("method", ["nearest", "gptq"])
def test_eight_bits_change_almost_nothing(tiny, method):
    tokens = sequences(LINES)
    small = compress(tiny, Recipe("x", Scheme(8), method), tokens)
    assert all(isinstance(x, Packed) for x in small.linears.values())
    assert small.nbytes < tiny.nbytes / 3
    assert drift(answer_chances(tiny, tokens), answer_chances(small, tokens)) < 1e-3


def test_gptq_drifts_less_than_rounding(tiny):
    tokens = sequences(make_lines(200, 6))
    full = answer_chances(tiny, tokens)
    near, smart = (
        drift(full, answer_chances(compress(tiny, Recipe("x", Scheme(3), m), tokens), tokens))
        for m in ("nearest", "gptq")
    )
    assert 0 < smart < near


def test_gptq_needs_examples(tiny):
    with pytest.raises(ValueError, match="calibration"):
        compress(tiny, Recipe("x", Scheme(4), "gptq"))
    with pytest.raises(ValueError, match="method"):
        Recipe("x", Scheme(4), "magic")


def test_mixed_widths_meet_the_budget(tiny):
    tokens = sequences(LINES)
    recipe, drifts = mixed_recipe(tiny, tokens, 3.0)
    sizes = {n: tiny.weight(n).size for n in tiny.linears}
    average = sum(dict(recipe.bits_for)[n] * s for n, s in sizes.items()) / sum(sizes.values())
    assert 2.5 < average <= 3.0
    assert all(d[2] > d[6] for d in drifts.values())
    with pytest.raises(ValueError, match="budget"):
        mixed_recipe(tiny, tokens, 1.0)


def test_loss_is_the_surprise_at_the_right_answer(tiny):
    tokens = sequences(LINES)
    assert answer_loss(tiny, tokens) == pytest.approx(np.log(tiny.config.vocab), rel=0.5)


# Files


def test_models_survive_saving(tiny, tmp_path):
    tokens = prompts([x.text for x in LINES])
    mixed = Recipe("x", Scheme(4), bits_for=(("b0.fc1", 2), ("b1.qkv", 3)))
    for model in (tiny, compress(tiny, mixed)):
        store.save(model, tmp_path / "m.npz")
        back = store.load(tmp_path / "m.npz")
        np.testing.assert_allclose(back.forward(tokens)[0], model.forward(tokens)[0], atol=2e-2)
        assert back.linear_bytes == model.linear_bytes


def test_a_damaged_file_is_refused(tiny, tmp_path):
    path = tmp_path / "m.npz"
    store.save(tiny, path)
    whole = path.read_bytes()
    path.write_bytes(whole[: len(whole) // 2])
    with pytest.raises(store.DamagedModel):
        store.load(path)
    with pytest.raises(store.DamagedModel):
        store.load(tmp_path / "missing.npz")


def test_a_file_with_one_changed_weight_is_refused(tiny, tmp_path):
    path = tmp_path / "m.npz"
    store.save(tiny, path)
    with np.load(path) as file:
        arrays = {k: file[k].copy() for k in file.files}
    arrays["w/b0.qkv"][0, 0] += 1
    np.savez(path, **arrays)
    with pytest.raises(store.DamagedModel, match="checksum"):
        store.load(path)


# Scoring


def test_scores_count_what_they_say():
    lines = [Line("", "610910", "CN"), Line("", "610910", "--"), Line("", "871200", "IT")]
    full = Answers(("610910CN", "610910--", "871160IT"), np.array([0.9, 0.9, 0.9]))
    small = Answers(("610910CN", "610910CN", "999999IT"), np.array([0.9, 0.2, 0.9]))
    s = score(small, lines, full, threshold=0.5)
    assert (s.exact, s.code, s.origin) == pytest.approx((1 / 3, 2 / 3, 2 / 3))
    assert (s.flips, s.broken, s.real_code) == pytest.approx((2 / 3, 1 / 3, 2 / 3))
    assert (s.kept, s.kept_wrong) == pytest.approx((2 / 3, 1 / 2))


def test_calibration_gap():
    assert calibration_gap(np.array([1.0, 1.0]), np.array([True, True])) == 0
    assert calibration_gap(np.array([1.0, 1.0]), np.array([True, False])) == pytest.approx(0.5)


def test_threshold_keeps_as_much_as_the_limit_allows():
    lines = [Line("", "610910", "CN")] * 4
    answers = Answers(("610910CN", "610910CN", "wrong", "610910CN"), np.array([0.9, 0.8, 0.7, 0.6]))
    assert threshold_for(answers, lines, 0.0) == 0.8
    assert threshold_for(answers, lines, 0.25) == 0.6


def test_difference_is_paired():
    a = np.array([1, 1, 0, 1] * 50)
    assert difference(a, a) == (0.0, 0.0, 0.0)
    mean, low, high = difference(a, np.zeros(200))
    assert low < mean == 0.75 < high


# The model in the repository


def test_the_shipped_model_is_small_and_right(shipped):
    metrics = json.loads((ARTIFACTS / "metrics.json").read_text())
    row = next(r for r in metrics["models"] if r["name"] == metrics["shipped"])
    assert shipped.nbytes == row["bytes"] < 300 * 1024
    lines = make_lines(300, 1234, MESSY)
    assert ask(shipped, lines).right(lines).mean() > 0.93


def test_asking_from_the_command_line(shipped, capsys):
    assert main(["ask"]) == 0
    out = capsys.readouterr().out
    assert "620461" in out and "origin IT" in out
    assert "goods not recognised" in out
    assert main(["ask", "--model", "nowhere.npz"]) == 1
    assert "not a readable model" in capsys.readouterr().err


def test_asking_needs_nothing_but_numpy():
    code = (
        "import sys; from customs_model_quantisation.cli import main; main(['ask', 'silk dress']);"
        "sys.exit(any(m in sys.modules for m in ('sklearn', 'torch', 'matplotlib')))"
    )
    source = str(ARTIFACTS.parent / "src")
    run = subprocess.run([sys.executable, "-c", code], env={**os.environ, "PYTHONPATH": source})
    assert run.returncode == 0


def test_unknown_goods_go_to_a_person():
    assert sum(names_known_goods(t) for t in OTHER_GOODS) <= 2
    lines = make_lines(1000, 77)
    assert sum(names_known_goods(x.text) for x in lines) > 980
    assert not names_known_goods("")


@pytest.mark.parametrize(
    ("text", "known"),
    [
        ("silk trousrs navy", True),
        ("bed steel frame", False),
        ("steel bed frame", True),
        ("tee", True),
        ("team kit", False),
    ],
)
def test_product_names_are_matched_whole_and_in_order(text, known):
    assert names_known_goods(text) is known


def test_training_matches_the_numpy_model():
    pytest.importorskip("torch")
    from customs_model_quantisation.model import Config
    from customs_model_quantisation.train import train

    model = train(
        Config(layers=1, width=32, heads=2), steps=30, batch=32, lines=500, log=lambda _: None
    )
    fresh = train(
        Config(layers=1, width=32, heads=2), steps=1, batch=32, lines=500, log=lambda _: None
    )
    tokens = sequences(LINES)
    assert answer_loss(model, tokens) < answer_loss(fresh, tokens)
