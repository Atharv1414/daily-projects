"""The full comparison: every recipe on the same lines, written to one JSON file."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import numpy as np

from .baseline import LinearBaseline
from .compress import Recipe, answer_loss, compress, mixed_recipe
from .data import MESSY, make_lines, training_lines
from .evaluate import Answers, ask, difference, score, threshold_for
from .model import Dense, Model
from .packed import Packed
from .quantise import Scheme
from .vocab import prompts, sequences

TRAIN_SEED, CALIBRATION_SEED, THRESHOLD_SEED, TEST_SEED = 1, 2, 3, 99
"""Different lines for training, for fitting the packed weights, the threshold and scoring."""
WRONG_ALLOWED = 0.005


def recipes() -> list[Recipe]:
    return [
        Recipe("Rounded, 8 bits, one scale", Scheme(8, None)),
        Recipe("Rounded, 4 bits, one scale", Scheme(4, None)),
        Recipe("Rounded, 4 bits", Scheme(4)),
        Recipe("GPTQ, 4 bits", Scheme(4), "gptq"),
        Recipe("Rounded, 3 bits", Scheme(3)),
        Recipe("Rounded, 3 bits, fitted range", Scheme(3, fit_range=True)),
        Recipe("GPTQ, 3 bits", Scheme(3), "gptq"),
        Recipe("Rounded, 2 bits", Scheme(2)),
        Recipe("Rounded, 2 bits, fitted range", Scheme(2, fit_range=True)),
        Recipe("GPTQ, 2 bits", Scheme(2), "gptq"),
        Recipe("GPTQ, 2 bits, fitted range", Scheme(2, fit_range=True), "gptq"),
    ]


def run(
    model: Model,
    test_size: int = 4000,
    calibration_size: int = 512,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    calibration = sequences(training_lines(calibration_size, CALIBRATION_SEED))
    sets = {
        "tidy": make_lines(test_size, TEST_SEED),
        "messy": make_lines(test_size, TEST_SEED, MESSY),
    }
    # Set on a half-and-half mix, because nobody knows in advance how messy tomorrow's lines are.
    mix = make_lines(test_size // 2, THRESHOLD_SEED) + make_lines(
        test_size // 2, THRESHOLD_SEED, MESSY
    )
    threshold = threshold_for(ask(model, mix), mix, WRONG_ALLOWED)
    full = {name: ask(model, lines) for name, lines in sets.items()}
    weights = sum(model.weight(n).size for n in model.linears)

    def entry(name: str, answers: dict[str, Answers], cut: float, **facts: Any) -> dict[str, Any]:
        row = {"name": name, **facts}
        for key, lines in sets.items():
            row[key] = score(answers[key], lines, full[key], cut).as_dict()
            row[key]["against_full"] = [
                round(v, 5) for v in difference(answers[key].right(lines), full[key].right(lines))
            ]
        log(f"{name:36s} tidy {row['tidy']['exact']:.1%}  messy {row['messy']['exact']:.1%}")
        return row

    rows = [
        entry(
            "Full, 32 bits",
            full,
            threshold,
            bits=32.0,
            bytes=model.nbytes,
            loss=answer_loss(model, calibration),
        )
    ]

    log("Measuring how much each layer minds")
    mixed, rise = mixed_recipe(model, calibration, 3.0)
    lean, _ = mixed_recipe(model, calibration, 2.5)
    for recipe in [*recipes(), mixed, lean]:
        began = time.perf_counter()
        small = compress(model, recipe, calibration)
        seconds = time.perf_counter() - began
        rows.append(
            entry(
                recipe.name,
                {k: ask(small, v) for k, v in sets.items()},
                threshold,
                bits=round(small.linear_bytes * 8 / weights, 3),
                bytes=small.nbytes,
                loss=answer_loss(small, calibration),
                seconds=round(seconds, 2),
            )
        )

    baselines = []
    training = training_lines(60_000, TRAIN_SEED)
    for name, linear in (
        ("Letter runs, 20,000, 32 bits", LinearBaseline(20_000).fit(training)),
        ("Letter runs, 5,000, 8 bits", LinearBaseline(5_000).fit(training).pack()),
    ):
        cut = threshold_for(linear.ask(mix), mix, WRONG_ALLOWED)
        baselines.append(
            entry(name, {k: linear.ask(v) for k, v in sets.items()}, cut, bytes=linear.nbytes)
        )
    return {
        "test_lines": test_size,
        "calibration_lines": calibration_size,
        "threshold": threshold,
        "shipped": lean.name,
        "wrong_allowed": WRONG_ALLOWED,
        "models": rows,
        "baselines": baselines,
        "layer_drift": {k: {str(b): round(v, 5) for b, v in r.items()} for k, r in rise.items()},
        "mixed_bits": dict(mixed.bits_for),
        "lean_bits": dict(lean.bits_for),
    }


def calibration_study(
    model: Model,
    sizes: tuple[int, ...] = (4, 16, 64, 256, 1024),
    seeds: int = 3,
    test_size: int = 2000,
) -> list[dict[str, Any]]:
    """How many example lines GPTQ needs, at three bits, scored on messy lines."""
    lines = make_lines(test_size, TEST_SEED, MESSY)
    rows = []
    for size in sizes:
        scores = []
        for seed in range(seeds):
            sample = sequences(training_lines(size, 1000 + seed))
            small = compress(model, Recipe("x", Scheme(3), "gptq"), sample)
            scores.append(float(ask(small, lines).right(lines).mean()))
        rows.append({"lines": size, "exact": [round(s, 4) for s in scores]})
    return rows


def speed(model: Model, small: Model, repeats: int = 30) -> dict[str, float]:
    """Median milliseconds to answer one line, three ways."""
    line = prompts([make_lines(1, 5)[0].text])
    thrifty = small.with_linears(
        {
            n: Packed(x.data, x.scale, x.zero, x.shape, x.scheme, keep=False)
            for n, x in small.linears.items()
            if isinstance(x, Packed)
        }
    )

    def median(m: Model) -> float:
        m.answer(line)
        times = []
        for _ in range(repeats):
            began = time.perf_counter()
            m.answer(line)
            times.append(time.perf_counter() - began)
        return round(float(np.median(times)) * 1000, 2)

    assert all(isinstance(x, Dense) for x in model.linears.values())
    return {
        "full": median(model),
        "packed_unpacked_once": median(small),
        "packed_unpacked_each_time": median(thrifty),
    }
