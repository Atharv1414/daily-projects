"""Stable entity ids across runs.

Downstream systems (valuations, alerts, a CRM) key on our property id, so a rerun must not renumber
everything. Each new clustering is reconciled with the previous one:

- a cluster made only of new listings gets a fresh id;
- a cluster containing listings from one existing entity keeps that id;
- a cluster joining several existing entities keeps the oldest id and records a merge;
- when an existing entity's listings end up in several clusters (a split), the largest part keeps
  the id, the others get fresh ids, and a split is recorded.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


@dataclass
class Assignment:
    entity_of: dict[str, str]
    events: list[tuple[str, str, str | None]] = field(
        default_factory=list
    )  # (event, entity, other)


def _id_number(entity_id: str) -> int:
    return int(entity_id[1:])


def assign(
    clusters: Sequence[set[str]],
    previous: Mapping[str, str],
    next_id: callable,  # type: ignore[valid-type]
) -> Assignment:
    entity_of: dict[str, str] = {}
    events: list[tuple[str, str, str | None]] = []
    claimed: set[str] = set()

    # Biggest clusters first, so the largest part of a split keeps the old id.
    for members in sorted(clusters, key=lambda c: (-len(c), min(c))):
        old = Counter(previous[m] for m in members if m in previous)
        candidates = [
            eid for eid, _ in sorted(old.items(), key=lambda kv: (_id_number(kv[0]), kv[0]))
        ]
        keep = next((eid for eid in candidates if eid not in claimed), None)
        if keep is None:
            keep = next_id()
            if candidates:
                events.append(("split", keep, candidates[0]))
            else:
                events.append(("new", keep, None))
        claimed.add(keep)
        for other in candidates:
            if other != keep and other not in claimed:
                events.append(("merge", keep, other))
                claimed.add(other)
        for m in members:
            entity_of[m] = keep
    return Assignment(entity_of, events)


def members_by_entity(entity_of: Mapping[str, str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for listing, entity in entity_of.items():
        out[entity].append(listing)
    return out
