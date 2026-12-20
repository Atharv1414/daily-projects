"""Counts .blt files a second time, in another language and with exact fractions.

Usage: python tools/cross_check.py FILE.blt [FILE.blt ...]

Needs only the standard library. For each file it prints the candidates elected (by ballot-paper
number) under the statutory count and under Meek's method, then how often the two differ. Ties are
settled by ballot-paper order here, so only compare files whose C# count reports no lot.
"""

import sys
from fractions import Fraction
from pathlib import Path


def read(path):
    lines = Path(path).read_text().splitlines()
    candidates, seats = map(int, lines[0].split())
    papers = []
    for line in lines[1:]:
        numbers = [int(n) for n in line.split()]
        if numbers[0] == 0:
            return candidates, seats, papers
        papers.append((numbers[0], [n - 1 for n in numbers[1:-1]]))
    raise ValueError(f"{path}: no closing 0")


def statutory(candidates, seats, papers):
    quota = sum(count for count, _ in papers) // (seats + 1) + 1
    value = [Fraction(1)] * len(papers)
    holder = [ranking[0] for _, ranking in papers]
    hopeful, waiting, finished, elected = set(range(candidates)), set(), set(), []
    while True:
        votes = dict.fromkeys(range(candidates), Fraction(0))
        for i, (count, _) in enumerate(papers):
            if holder[i] is not None:
                votes[holder[i]] += count * value[i]
        for c in sorted(hopeful):
            if votes[c] >= quota:
                hopeful.discard(c)
                elected.append(c)
                if votes[c] > quota:
                    waiting.add(c)
        if len(elected) >= seats:
            return set(elected)
        if len(hopeful) <= seats - len(elected):
            return set(elected) | hopeful
        if waiting:
            source = max(waiting, key=lambda c: votes[c])
            waiting.discard(source)
            finished.add(source)
        else:
            source = min(hopeful, key=lambda c: votes[c])
            hopeful.discard(source)
        for i, (_, ranking) in enumerate(papers):
            if holder[i] != source:
                continue
            if source in finished:
                exact = (votes[source] - quota) * value[i] / votes[source]
                value[i] = Fraction(int(exact * 100_000), 100_000)
            rest = ranking[ranking.index(source) + 1 :]
            holder[i] = next((c for c in rest if c in hopeful), None)


def meek(candidates, seats, papers):
    keep = [1.0] * candidates
    hopeful, elected = set(range(candidates)), set()
    while len(hopeful) + len(elected) > seats:
        previous = float("inf")
        while True:
            votes, exhausted = [0.0] * candidates, 0.0
            for count, ranking in papers:
                left = float(count)
                for c in ranking:
                    votes[c] += left * keep[c]
                    left *= 1 - keep[c]
                exhausted += left
            quota = sum(votes) / (seats + 1) + 1e-9
            reached = {c for c in hopeful if votes[c] >= quota}
            hopeful -= reached
            elected |= reached
            if len(elected) >= seats:
                return elected
            surplus = sum(max(0.0, votes[c] - quota) for c in elected)
            if not reached and (surplus < 1e-6 or surplus >= previous):
                break
            previous = surplus
            for c in elected:
                keep[c] *= quota / votes[c]
        lowest = min(sorted(hopeful), key=lambda c: votes[c])
        hopeful.discard(lowest)
        keep[lowest] = 0.0
    return hopeful | elected


def main(paths):
    differ = 0
    for path in paths:
        election = read(path)
        by_statute, by_meek = statutory(*election), meek(*election)
        differ += by_statute != by_meek
        print(Path(path).name, *(c + 1 for c in sorted(by_statute)), "| Meek", *(c + 1 for c in sorted(by_meek)))
    print(f"{differ} of {len(paths)} wards elect different people under Meek's method")


if __name__ == "__main__":
    main(sys.argv[1:])
