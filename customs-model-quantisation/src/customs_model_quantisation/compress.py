"""Compressing a whole model: which method, how many bits, and which layers can take it."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .model import KINDS, Model, softmax
from .packed import Packed
from .quantise import Scheme, gptq, round_to_nearest
from .vocab import PROMPT_LENGTH

Array = np.ndarray
METHODS = ("nearest", "gptq")


@dataclass(frozen=True)
class Recipe:
    """How to compress a model. ``bits_for`` overrides the bits of single layers."""

    name: str
    scheme: Scheme
    method: str = "nearest"
    bits_for: tuple[tuple[str, int], ...] = ()

    def __post_init__(self) -> None:
        if self.method not in METHODS:
            raise ValueError(f"method must be one of {METHODS}")

    def scheme_for(self, layer: str) -> Scheme:
        return replace(self.scheme, bits=dict(self.bits_for).get(layer, self.scheme.bits))


def grams(model: Model, tokens: Array, layers: set[str], batch: int = 128) -> dict[str, Array]:
    """Sum of ``x xT`` over the inputs of the named matrices, padding left out."""
    totals: dict[str, Array] = {}
    for start in range(0, len(tokens), batch):
        part = tokens[start : start + batch]
        real = part != 0

        def observe(name: str, x: Array, real: Array = real) -> None:
            if name in layers:
                rows = x[real].astype(np.float64)
                totals[name] = totals.get(name, 0.0) + rows.T @ rows

        model.forward(part, observe=observe)
    return totals


def compress(model: Model, recipe: Recipe, calibration: Array | None = None) -> Model:
    """Pack every matrix. GPTQ goes in the order data flows, so each layer is fitted to inputs that
    already carry the errors of the layers before it."""
    if recipe.method == "gptq" and calibration is None:
        raise ValueError("GPTQ needs calibration lines")
    result = model
    for block in range(model.config.layers):
        for kind in KINDS:
            name = f"b{block}.{kind}"
            weight, scheme = model.weight(name), recipe.scheme_for(name)
            if recipe.method == "gptq":
                assert calibration is not None
                levels = gptq(weight, grams(result, calibration, {name})[name], scheme)
            else:
                levels = round_to_nearest(weight, scheme)
            result = result.with_linears({name: Packed.from_levels(levels)})
    return result


def answer_loss(model: Model, sequences: Array) -> float:
    """Mean surprise, in nats, at each letter of the right answers."""
    chances = answer_chances(model, sequences)
    right = np.take_along_axis(chances, sequences[:, PROMPT_LENGTH:, None], 2)
    return float(-np.log(right + 1e-12).mean())


def answer_chances(model: Model, sequences: Array, batch: int = 256) -> Array:
    """Probabilities at each letter of the answer, given the right letters before it."""
    parts = [
        softmax(model.forward(sequences[i : i + batch, :-1])[0][:, PROMPT_LENGTH - 1 :])
        for i in range(0, len(sequences), batch)
    ]
    return np.concatenate(parts).astype(np.float64)


def drift(full: Array, other: Array) -> float:
    """Mean divergence, in nats, of one set of probabilities from the full model's.

    Loss is too blunt for this: a layer can change many answers and leave the average loss alone.
    """
    return float((full * (np.log(full + 1e-12) - np.log(other + 1e-12))).sum(-1).mean())


def mixed_recipe(
    model: Model, calibration: Array, target_bits: float, group: int = 32
) -> tuple[Recipe, dict[str, dict[int, float]]]:
    """Choose bits layer by layer to meet an average, spending them where they matter.

    Each layer is packed alone at every width and the drift from the full model is measured.
    Starting with the most bits everywhere, the cheapest cut (least drift per bit saved) is made
    until the budget is met. This
    assumes the drifts add up, which is only roughly true.
    """
    choices = (6, 5, 4, 3, 2)
    full = answer_chances(model, calibration)
    names = list(model.linears)
    sizes = {n: model.weight(n).size for n in names}
    stats = grams(model, calibration, set(names))
    rise: dict[str, dict[int, float]] = {}
    for name in names:
        rise[name] = {}
        for bits in choices:
            levels = gptq(model.weight(name), stats[name], Scheme(bits, group))
            trial = model.with_linears({name: Packed.from_levels(levels)})
            rise[name][bits] = drift(full, answer_chances(trial, calibration))

    bits_for = dict.fromkeys(names, choices[0])
    total = sum(sizes.values())
    while sum(bits_for[n] * sizes[n] for n in names) / total > target_bits + 1e-9:
        options = [n for n in names if bits_for[n] > choices[-1]]
        if not options:
            raise ValueError("The budget is below the smallest width")

        def price(name: str) -> float:
            now = bits_for[name]
            lower = choices[choices.index(now) + 1]
            return (rise[name][lower] - rise[name][now]) / ((now - lower) * sizes[name])

        cut = min(options, key=price)
        bits_for[cut] = choices[choices.index(bits_for[cut]) + 1]
    scheme = Scheme(4, group)
    return Recipe(
        f"GPTQ, mixed, {target_bits:g} bits on average", scheme, "gptq", tuple(bits_for.items())
    ), rise
