"""Turning pairwise matches into entities.

Matching is pairwise, but entities are transitive: if A=B and B=C then A=C, even when A and C
look nothing alike. Plain union-find therefore over-merges: one bad edge can chain two whole
buildings together. So clusters are checked against cannot-link rules (two different flat numbers,
or two different house numbers, are never the same property) and any cluster that breaks one is
rebuilt greedily from its strongest edges, refusing any edge that would join a conflicting pair.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping

from .models import Listing
from .similarity import unit_key


class UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}
        self.members: dict[str, set[str]] = {}

    def add(self, item: str) -> None:
        if item not in self.parent:
            self.parent[item] = item
            self.members[item] = {item}

    def find(self, item: str) -> str:
        self.add(item)
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:  # path compression
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, a: str, b: str) -> str:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return ra
        if len(self.members[ra]) < len(self.members[rb]):
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.members[ra] |= self.members.pop(rb)
        return ra

    def groups(self) -> list[set[str]]:
        return [set(m) for m in self.members.values()]


def conflicts(a: Listing, b: Listing) -> bool:
    """True when two listings cannot be the same home whatever their other fields say."""
    a_num, a_unit = unit_key(a)
    b_num, b_unit = unit_key(b)
    if a_num and b_num and a_num != b_num:
        return True
    if a_unit and b_unit and a_unit != b_unit:
        return True
    return bool(a.house_name and b.house_name and a.house_name != b.house_name)


def cluster(
    ids: Iterable[str],
    edges: Iterable[tuple[str, str, float]],
    listings: Mapping[str, Listing],
) -> tuple[list[set[str]], int]:
    """Returns clusters and how many were split because of a cannot-link conflict."""
    edges = list(edges)
    uf = UnionFind()
    for item in ids:
        uf.add(item)
    for left, right, _ in edges:
        uf.union(left, right)

    by_root: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
    for edge in edges:
        by_root[uf.find(edge[0])].append(edge)

    result: list[set[str]] = []
    splits = 0
    for group in uf.groups():
        members = sorted(group)
        if len(members) <= 2 or not _has_conflict(members, listings):
            if len(members) == 2 and _has_conflict(members, listings):
                result.extend({m} for m in members)
                splits += 1
            else:
                result.append(group)
            continue
        splits += 1
        result.extend(_constrained(members, by_root[uf.find(members[0])], listings))
    return result, splits


def _has_conflict(members: list[str], listings: Mapping[str, Listing]) -> bool:
    return any(
        conflicts(listings[a], listings[b]) for i, a in enumerate(members) for b in members[i + 1 :]
    )


def _constrained(
    members: list[str], edges: list[tuple[str, str, float]], listings: Mapping[str, Listing]
) -> list[set[str]]:
    groups = {m: {m} for m in members}
    owner = {m: m for m in members}
    for left, right, _ in sorted(edges, key=lambda e: -e[2]):
        ga, gb = owner[left], owner[right]
        if ga == gb:
            continue
        if any(conflicts(listings[x], listings[y]) for x in groups[ga] for y in groups[gb]):
            continue
        groups[ga] |= groups.pop(gb)
        for item in groups[ga]:
            owner[item] = ga
    return list(groups.values())
