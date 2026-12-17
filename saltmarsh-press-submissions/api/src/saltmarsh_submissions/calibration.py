"""Reader calibration: some readers are harsh and some are generous. If the shortlist is a
plain average of raw scores, a manuscript's chances depend on who happened to claim it.

Each reader's leniency is estimated from the manuscripts they shared with other readers:
the average of (their total − the other readers' mean total). It is shrunk towards zero
for readers with few shared reads, so one generous evening doesn't brand a new reader,
then subtracted from their scores before reads are combined.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from math import sqrt
from statistics import mean

SHRINKAGE_READS = 8  # a reader with this many shared reads gets half their raw leniency


@dataclass(frozen=True)
class Read:
    submission: str
    reader: str
    total: int


@dataclass(frozen=True)
class ReaderStats:
    reader: str
    reads: int
    shared: int
    mean_total: float
    leniency: float  # points out of 20, after shrinkage
    raw_leniency: float
    mean_abs_gap: float  # mean |own − others| on shared manuscripts
    correlation: float | None  # with the other readers' mean


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3:
        return None
    mx, my = mean(xs), mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / sqrt(sxx * syy)


def reader_stats(reads: list[Read]) -> dict[str, ReaderStats]:
    by_submission: dict[str, list[Read]] = defaultdict(list)
    by_reader: dict[str, list[Read]] = defaultdict(list)
    for r in reads:
        by_submission[r.submission].append(r)
        by_reader[r.reader].append(r)

    stats: dict[str, ReaderStats] = {}
    for reader, own in by_reader.items():
        gaps: list[float] = []
        mine: list[float] = []
        theirs: list[float] = []
        for r in own:
            others = [o.total for o in by_submission[r.submission] if o.reader != reader]
            if others:
                gaps.append(r.total - mean(others))
                mine.append(r.total)
                theirs.append(mean(others))
        raw = mean(gaps) if gaps else 0.0
        shrunk = raw * len(gaps) / (len(gaps) + SHRINKAGE_READS)
        stats[reader] = ReaderStats(
            reader=reader,
            reads=len(own),
            shared=len(gaps),
            mean_total=round(mean(r.total for r in own), 2),
            leniency=round(shrunk, 2),
            raw_leniency=round(raw, 2),
            mean_abs_gap=round(mean(abs(g) for g in gaps), 2) if gaps else 0.0,
            correlation=None if (c := _pearson(mine, theirs)) is None else round(c, 3),
        )
    return stats


def adjusted_total(total: int, reader: str, stats: dict[str, ReaderStats]) -> float:
    lean = stats[reader].leniency if reader in stats else 0.0
    return max(4.0, min(20.0, total - lean))


BANDS = (7, 10, 13, 16, 20)  # 4–7, 8–10, 11–13, 14–16, 17–20


def band(total: float) -> int:
    for i, upper in enumerate(BANDS):
        if total <= upper:
            return i
    return len(BANDS) - 1


def weighted_kappa(pairs: list[tuple[int, int]], categories: int = len(BANDS)) -> float | None:
    """Cohen's quadratic-weighted kappa for two raters on ordered categories 0..k−1:
    1 is perfect agreement, 0 is what chance would give."""
    if not pairs:
        return None
    n = len(pairs)
    k = categories
    observed = [[0.0] * k for _ in range(k)]
    for a, b in pairs:
        if not (0 <= a < k and 0 <= b < k):
            raise ValueError("category out of range")
        observed[a][b] += 1
    row = [sum(observed[i]) for i in range(k)]
    col = [sum(observed[i][j] for i in range(k)) for j in range(k)]
    weight = [[((i - j) ** 2) / ((k - 1) ** 2) for j in range(k)] for i in range(k)]
    num = sum(weight[i][j] * observed[i][j] for i in range(k) for j in range(k))
    den = sum(weight[i][j] * row[i] * col[j] / n for i in range(k) for j in range(k))
    if den == 0:
        return 1.0
    return 1.0 - num / den


def first_pair_kappa(
    reads: list[Read], adjust: dict[str, ReaderStats] | None = None
) -> float | None:
    """Agreement between the first two reads of every manuscript, raw or calibrated."""
    by_submission: dict[str, list[Read]] = defaultdict(list)
    for r in reads:
        by_submission[r.submission].append(r)
    pairs = []
    for rs in by_submission.values():
        if len(rs) < 2:
            continue
        a, b = rs[0], rs[1]
        ta = adjusted_total(a.total, a.reader, adjust) if adjust else a.total
        tb = adjusted_total(b.total, b.reader, adjust) if adjust else b.total
        pairs.append((band(ta), band(tb)))
    return weighted_kappa(pairs)
