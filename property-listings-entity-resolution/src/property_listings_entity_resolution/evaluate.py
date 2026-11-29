"""Measuring entity resolution against the generator's ground truth.

Two views, because they disagree in useful ways: pairwise precision/recall counts every pair of
listings put in the same entity, so one giant wrong cluster dominates; B-cubed scores each listing
by how much its cluster overlaps its true cluster, so every listing counts equally.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .models import Listing
from .similarity import unit_key


@dataclass(frozen=True)
class Scores:
    pairwise_precision: float
    pairwise_recall: float
    pairwise_f1: float
    bcubed_precision: float
    bcubed_recall: float
    bcubed_f1: float
    predicted_entities: int
    true_entities: int


def read_truth(path: Path) -> dict[str, int]:
    with path.open() as fh:
        return {row["listing_id"]: int(row["property_id"]) for row in csv.DictReader(fh)}


def _pairs(groups: Mapping[object, list[str]]) -> set[tuple[str, str]]:
    out = set()
    for members in groups.values():
        ordered = sorted(members)
        for i, a in enumerate(ordered):
            for b in ordered[i + 1 :]:
                out.add((a, b))
    return out


def _f1(p: float, r: float) -> float:
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def score(predicted: Mapping[str, str], truth: Mapping[str, int]) -> Scores:
    ids = [i for i in predicted if i in truth]
    pred_groups: dict[object, list[str]] = defaultdict(list)
    true_groups: dict[object, list[str]] = defaultdict(list)
    for i in ids:
        pred_groups[predicted[i]].append(i)
        true_groups[truth[i]].append(i)

    pred_pairs, true_pairs = _pairs(pred_groups), _pairs(true_groups)
    tp = len(pred_pairs & true_pairs)
    p = tp / len(pred_pairs) if pred_pairs else 1.0
    r = tp / len(true_pairs) if true_pairs else 1.0

    pred_sets = {k: set(v) for k, v in pred_groups.items()}
    true_sets = {k: set(v) for k, v in true_groups.items()}
    bp = br = 0.0
    for i in ids:
        mine, real = pred_sets[predicted[i]], true_sets[truth[i]]
        overlap = len(mine & real)
        bp += overlap / len(mine)
        br += overlap / len(real)
    n = len(ids) or 1
    return Scores(
        p, r, _f1(p, r), bp / n, br / n, _f1(bp / n, br / n), len(pred_groups), len(true_groups)
    )


def exact_key_baseline(listings: Mapping[str, Listing]) -> dict[str, str]:
    """What a team without entity resolution does: join on postcode + normalised first line."""
    out = {}
    for lid, x in listings.items():
        number, unit = unit_key(x)
        out[lid] = f"{x.postcode}|{unit}|{number or x.house_name}|{x.street}"
    return out
