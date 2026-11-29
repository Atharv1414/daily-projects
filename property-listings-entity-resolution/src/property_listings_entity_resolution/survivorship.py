"""Golden records: one best version of each property, with the listing each value came from.

Rules differ by attribute because the sources differ in what they get right. Agents know the
bedroom count; portals are first to show a price cut; postcodes are best decided by majority.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from .models import GoldenRecord, Listing, PropertyType, Source
from .normalise import display_address


def _trusted(listings: Sequence[Listing], trust: Sequence[Source]) -> list[Listing]:
    rank = {s: i for i, s in enumerate(trust)}
    return sorted(
        listings, key=lambda x: (rank.get(x.source, 99), -x.feed_date.toordinal(), x.listing_id)
    )


def _vote(
    values: list[tuple[object, Listing]], trust: Sequence[Source]
) -> tuple[object, Listing] | None:
    """Most common non-null value; ties go to the most trusted source."""
    present = [(v, x) for v, x in values if v is not None]
    if not present:
        return None
    counts = Counter(v for v, _ in present)
    best = max(counts.values())
    tied = {v for v, c in counts.items() if c == best}
    for listing in _trusted([x for v, x in present if v in tied], trust):
        value = next(v for v, x in present if x is listing)
        return value, listing
    return None


def golden_record(
    entity_id: str, listings: Sequence[Listing], trust: Sequence[Source]
) -> GoldenRecord:
    if not listings:
        raise ValueError("an entity needs at least one listing")
    ordered = _trusted(listings, trust)
    provenance: dict[str, str] = {}

    postcode = _vote([(x.postcode, x) for x in listings], trust)
    provenance["postcode"] = postcode[1].listing_id if postcode else ""

    with_address = [x for x in ordered if x.street] or ordered
    address_source = with_address[0]
    provenance["address"] = address_source.listing_id

    beds = _vote([(x.bedrooms, x) for x in listings], trust)
    provenance["bedrooms"] = beds[1].listing_id if beds else ""

    typed = [x for x in ordered if x.property_type != PropertyType.UNKNOWN]
    ptype = typed[0].property_type if typed else PropertyType.UNKNOWN
    provenance["property_type"] = typed[0].listing_id if typed else ""

    # The newest observation wins for price and status; trust breaks same-day ties.
    latest = max(listings, key=lambda x: (x.feed_date, -trust.index(x.source), x.listing_id))
    provenance["asking_price"] = provenance["status"] = latest.listing_id

    return GoldenRecord(
        entity_id=entity_id,
        address=display_address(address_source),
        postcode=postcode[0] if postcode else None,  # type: ignore[arg-type]
        bedrooms=beds[0] if beds else None,  # type: ignore[arg-type]
        property_type=ptype,
        asking_price_pence=latest.price_pence,
        status=latest.status,
        first_seen=min(x.feed_date for x in listings),
        last_seen=max(x.feed_date for x in listings),
        sources=tuple(sorted({x.source.value for x in listings})),
        listing_count=len(listings),
        provenance=provenance,
    )
