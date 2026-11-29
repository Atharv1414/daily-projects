"""Parsers for the three feed formats. Each yields valid RawListings or quarantine entries."""

from __future__ import annotations

import csv
import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from .models import RawListing, Source


@dataclass(frozen=True, slots=True)
class Rejected:
    source: Source
    file: str
    line: int
    reason: str
    payload: str


Parsed = RawListing | Rejected

PRICE = re.compile(r"^£?\s*([0-9][0-9,]*)(?:\.([0-9]{2}))?$")


def parse_price_pounds(text: str) -> int | None:
    """'£450,000' or '450000.00' to pence; 'POA' and blanks to None."""
    match = PRICE.match(text.strip())
    if not match:
        return None
    pounds = int(match.group(1).replace(",", ""))
    pence = int(match.group(2) or 0)
    return pounds * 100 + pence


def _reject(source: Source, path: Path, line: int, reason: str, payload: object) -> Rejected:
    return Rejected(source, path.name, line, reason[:300], str(payload)[:500])


def _validate(source: Source, path: Path, line: int, payload: object, **fields: object) -> Parsed:
    try:
        return RawListing(source=source, **fields)
    except ValidationError as exc:
        first = exc.errors()[0]
        reason = f"{'.'.join(str(x) for x in first['loc'])}: {first['msg']}"
        return _reject(source, path, line, reason, payload)


def read_homefinder(path: Path, feed_date: date) -> Iterator[Parsed]:
    with path.open(newline="") as fh:
        for line, row in enumerate(csv.DictReader(fh), start=2):
            price = parse_price_pounds(row.get("asking_price") or "")
            if price is None:
                yield _reject(Source.HOMEFINDER, path, line, "asking_price: not a price", row)
                continue
            beds = row.get("beds") or ""
            yield _validate(
                Source.HOMEFINDER,
                path,
                line,
                row,
                source_id=row.get("listing_ref") or "",
                feed_date=feed_date,
                address=row.get("display_address") or "",
                postcode=None,  # embedded in the address; the normaliser extracts it
                price_pence=price,
                bedrooms=int(beds) if beds.isdigit() else None,
                property_type=row.get("property_type"),
                agent_name=row.get("branch") or None,
                status=row.get("status") or "for_sale",
            )


def read_nestwise(path: Path, feed_date: date) -> Iterator[Parsed]:
    with path.open() as fh:
        for line, text in enumerate(fh, start=1):
            if not text.strip():
                continue
            try:
                doc = json.loads(text)
            except json.JSONDecodeError as exc:
                yield _reject(Source.NESTWISE, path, line, f"invalid JSON: {exc.msg}", text)
                continue
            address = doc.get("address") or {}
            line1, town = address.get("line1") or "", address.get("town") or ""
            yield _validate(
                Source.NESTWISE,
                path,
                line,
                doc,
                source_id=str(doc.get("listingId") or ""),
                feed_date=date.fromisoformat(doc.get("capturedAt") or feed_date.isoformat()),
                address=f"{line1}, {town}" if town else line1,
                postcode=address.get("postcode"),
                price_pence=(doc.get("price") or {}).get("amountPence") or 0,
                bedrooms=doc.get("bedrooms"),
                property_type=doc.get("propertyType"),
                status=doc.get("status") or "for_sale",
            )


def read_agent(path: Path, feed_date: date) -> Iterator[Parsed]:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        yield _reject(Source.AGENT, path, 0, f"invalid XML: {exc}", "")
        return
    for line, node in enumerate(root.iter("property"), start=1):
        price = parse_price_pounds(node.findtext("price") or "")
        if price is None:
            yield _reject(
                Source.AGENT, path, line, "price: not a price", ET.tostring(node, "unicode")
            )
            continue
        beds = node.findtext("bedrooms") or ""
        yield _validate(
            Source.AGENT,
            path,
            line,
            ET.tostring(node, "unicode"),
            source_id=node.get("ref") or "",
            feed_date=date.fromisoformat(root.get("date") or feed_date.isoformat()),
            address=f"{node.findtext('address') or ''}, {node.findtext('town') or ''}",
            postcode=node.findtext("postcode") or None,
            price_pence=price,
            bedrooms=int(beds) if beds.isdigit() else None,
            property_type=node.findtext("type"),
            agent_name=node.findtext("branch"),
            status=node.get("status") or "for_sale",
        )


READERS = {
    "homefinder.csv": read_homefinder,
    "nestwise.jsonl": read_nestwise,
    "agent.xml": read_agent,
}


def read_file(path: Path, feed_date: date) -> Iterator[Parsed]:
    reader = READERS.get(path.name)
    if reader is None:
        raise ValueError(f"no reader for {path.name}")
    yield from reader(path, feed_date)
