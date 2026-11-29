"""Candidate generation. Comparing every pair of 30,000 listings is 450 million comparisons;
blocking cuts that to pairs that share a cheap key, at the risk of missing true matches whose
keys differ. Three passes cover each other's blind spots:

1. same postcode (most matches),
2. same building number and street sound-alike in the same town (catches missing postcodes),
3. sorted neighbourhood on "town street number" (catches typos in the postcode itself).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from .models import Listing
from .similarity import unit_key

log = logging.getLogger(__name__)


@dataclass
class BlockingStats:
    pairs: int = 0
    by_pass: dict[str, int] = field(default_factory=dict)
    skipped_blocks: list[tuple[str, int]] = field(default_factory=list)


def _street_code(street: str) -> str:
    """A crude phonetic key: first letter plus consonant skeleton of the first word."""
    word = street.split(" ")[0] if street else ""
    if not word:
        return ""
    tail = "".join(ch for ch in word[1:] if ch not in "AEIOUYHW")
    deduped = "".join(ch for i, ch in enumerate(tail) if i == 0 or ch != tail[i - 1])
    return (word[0] + deduped)[:4]


def _key_postcode(listing: Listing) -> str | None:
    return listing.postcode


def _key_number_street(listing: Listing) -> str | None:
    number, _ = unit_key(listing)
    ident = number or listing.house_name
    if not ident or not listing.town:
        return None
    return f"{listing.town}|{ident}|{_street_code(listing.street)}"


def candidate_pairs(
    listings: Sequence[Listing],
    max_block: int,
    window: int,
    only_involving: set[str] | None = None,
) -> tuple[set[tuple[str, str]], BlockingStats]:
    """Returns ordered (left, right) id pairs. With only_involving, pairs must touch a new listing:
    that is what makes an incremental run cheap."""
    stats = BlockingStats()
    pairs: set[tuple[str, str]] = set()

    def add(ids: Iterable[str], label: str) -> None:
        ids = sorted(set(ids))
        before = len(pairs)
        for i, left in enumerate(ids):
            for right in ids[i + 1 :]:
                if only_involving is None or left in only_involving or right in only_involving:
                    pairs.add((left, right))
        stats.by_pass[label] = stats.by_pass.get(label, 0) + len(pairs) - before

    for label, key in (("postcode", _key_postcode), ("number+street", _key_number_street)):
        blocks: dict[str, list[str]] = defaultdict(list)
        for listing in listings:
            if (value := key(listing)) is not None:
                blocks[value].append(listing.listing_id)
        for value, ids in blocks.items():
            if len(ids) > max_block:
                stats.skipped_blocks.append((f"{label}={value}", len(ids)))
                log.warning("skipping oversized block %s=%s (%d records)", label, value, len(ids))
                continue
            if only_involving is None or any(i in only_involving for i in ids):
                add(ids, label)

    ordered = sorted(listings, key=lambda x: (x.town, x.street, unit_key(x)[0] or "", x.listing_id))
    for i in range(len(ordered)):
        group = [x.listing_id for x in ordered[i : i + window]]
        add(group, "sorted-neighbourhood")

    stats.pairs = len(pairs)
    return pairs, stats
