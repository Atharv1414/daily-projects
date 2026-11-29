"""Address and attribute normalisation.

UK addresses arrive as "Flat 2, 14 Hyde Park Rd, Leeds LS6 2AB", as structured fields, or as
"14b Hyde Park Road". Matching is only as good as this step: every variant of the same address
should normalise to the same parts, and nothing that differs should be thrown away.
"""

from __future__ import annotations

import re

from .models import Listing, PropertyType, RawListing

POSTCODE = re.compile(r"\b([A-Z]{1,2}[0-9][A-Z0-9]?)\s*([0-9][A-Z]{2})\b")
FLAT = re.compile(r"\b(?:FLAT|APARTMENT|APT|UNIT)\s*([0-9]+[A-Z]?)\b,?\s*")
NUMBER = re.compile(r"^([0-9]+[A-Z]?)(?:\s*-\s*[0-9]+)?\b\s*")

ABBREVIATIONS = {
    "RD": "ROAD",
    "ST": "STREET",
    "AVE": "AVENUE",
    "AV": "AVENUE",
    "LN": "LANE",
    "DR": "DRIVE",
    "CL": "CLOSE",
    "CRES": "CRESCENT",
    "GDNS": "GARDENS",
    "GRN": "GREEN",
    "PL": "PLACE",
    "SQ": "SQUARE",
    "TER": "TERRACE",
    "TERR": "TERRACE",
    "CT": "COURT",
    "GRV": "GROVE",
    "PK": "PARK",
    "MT": "MOUNT",
}

TYPE_WORDS = {
    "DETACHED": PropertyType.DETACHED,
    "DETACHED HOUSE": PropertyType.DETACHED,
    "SEMI": PropertyType.SEMI,
    "SEMI-DETACHED": PropertyType.SEMI,
    "SEMI DETACHED": PropertyType.SEMI,
    "TERRACE": PropertyType.TERRACED,
    "TERRACED": PropertyType.TERRACED,
    "END TERRACE": PropertyType.TERRACED,
    "MID TERRACE": PropertyType.TERRACED,
    "FLAT": PropertyType.FLAT,
    "APARTMENT": PropertyType.FLAT,
    "MAISONETTE": PropertyType.FLAT,
    "BUNGALOW": PropertyType.BUNGALOW,
}


def normalise_postcode(value: str | None) -> str | None:
    """Uppercases and re-spaces a postcode; returns None if it is not a valid UK shape."""
    if not value:
        return None
    match = POSTCODE.search(value.upper())
    return f"{match.group(1)} {match.group(2)}" if match else None


def clean(text: str) -> str:
    text = text.upper().replace("&", " AND ")
    text = re.sub(r"[^A-Z0-9,\- ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def expand_words(text: str) -> str:
    """Expands abbreviations. "ST" is STREET at the end ("High St"), else SAINT ("St Ann's")."""
    words = text.split()
    out = []
    for i, word in enumerate(words):
        if word == "ST" and i < len(words) - 1:
            out.append("SAINT")
        else:
            out.append(ABBREVIATIONS.get(word, word))
    return " ".join(out)


def split_address(address: str, postcode_hint: str | None = None) -> dict[str, str | None]:
    """Splits a single-line address into flat, number or name, street and town.

    The last comma-separated part is treated as the town unless the address has only one part.
    A leading token that is not a number ("Rose Cottage") becomes the house name.
    """
    text = clean(address)
    postcode = normalise_postcode(postcode_hint) or normalise_postcode(text)
    if postcode:
        text = POSTCODE.sub("", text).strip(" ,")

    flat = None
    if found := FLAT.search(text):
        flat = found.group(1)
        text = (text[: found.start()] + text[found.end() :]).strip(" ,")

    parts = [p.strip() for p in text.split(",") if p.strip()]
    town = parts.pop() if len(parts) > 1 else ""
    first = parts[0] if parts else ""
    number = name = None
    if found := NUMBER.match(first):
        number = found.group(1)
        street = first[found.end() :]
    elif len(parts) > 1:
        name, street = first, parts[1]
    else:
        street = first

    # "14B" can mean flat B of number 14; keep the letter with the number, as Royal Mail does.
    return {
        "flat": flat,
        "house_number": number,
        "house_name": name,
        "street": expand_words(street.strip(" ,")),
        "town": expand_words(town),
        "postcode": postcode,
    }


def property_type(value: str | None) -> PropertyType:
    if not value:
        return PropertyType.UNKNOWN
    return TYPE_WORDS.get(clean(value).replace("HOUSE", "").strip(), PropertyType.UNKNOWN)


def to_listing(raw: RawListing) -> Listing:
    parts = split_address(raw.address, raw.postcode)
    return Listing(
        listing_id=f"{raw.source.value}:{raw.source_id}",
        source=raw.source,
        feed_date=raw.feed_date,
        flat=parts["flat"],
        house_number=parts["house_number"],
        house_name=parts["house_name"],
        street=parts["street"] or "",
        town=parts["town"] or "",
        postcode=parts["postcode"],
        price_pence=raw.price_pence,
        bedrooms=raw.bedrooms,
        property_type=property_type(raw.property_type),
        status=raw.status,
        description=raw.description,
    )


def display_address(listing: Listing) -> str:
    first = " ".join(p for p in (listing.house_number or listing.house_name, listing.street) if p)
    bits = [f"FLAT {listing.flat}" if listing.flat else None, first, listing.town, listing.postcode]
    return ", ".join(b for b in bits if b)
