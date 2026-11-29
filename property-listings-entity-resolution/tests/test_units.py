from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from property_listings_entity_resolution.clustering import UnionFind, cluster, conflicts
from property_listings_entity_resolution.config import Settings
from property_listings_entity_resolution.entities import assign
from property_listings_entity_resolution.ingest import parse_price_pounds
from property_listings_entity_resolution.models import Listing, PropertyType, RawListing, Source
from property_listings_entity_resolution.normalise import (
    normalise_postcode,
    split_address,
    to_listing,
)
from property_listings_entity_resolution.similarity import MISSING, compare, jaro_winkler, unit_key
from property_listings_entity_resolution.survivorship import golden_record


def make(
    lid="homefinder:1",
    number="14",
    flat=None,
    street="HYDE PARK ROAD",
    postcode="LS6 2AB",
    price=25_000_000,
    beds=3,
    source=Source.HOMEFINDER,
    day=3,
    name=None,
    ptype=PropertyType.TERRACED,
):
    return Listing(
        lid,
        source,
        date(2025, 11, day),
        flat,
        number,
        name,
        street,
        "LEEDS",
        postcode,
        price,
        beds,
        ptype,
        "for_sale",
        "",
    )


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        (
            "14 Hyde Park Rd, Leeds LS6 2AB",
            ("14", None, None, "HYDE PARK ROAD", "LEEDS", "LS6 2AB"),
        ),
        ("Flat 2, 14 Hyde Park Rd, Leeds", ("14", "2", None, "HYDE PARK ROAD", "LEEDS", None)),
        (
            "14B Hyde Park Road, LEEDS ls62ab",
            ("14B", None, None, "HYDE PARK ROAD", "LEEDS", "LS6 2AB"),
        ),
        (
            "Rose Cottage, Mill Ln, Hebden Bridge",
            (None, None, "ROSE COTTAGE", "MILL LANE", "HEBDEN BRIDGE", None),
        ),
        ("3 St Anns Cl, York YO1 7HH", ("3", None, None, "SAINT ANNS CLOSE", "YORK", "YO1 7HH")),
        ("Apartment 7, 2-4 High St, Bristol", ("2", "7", None, "HIGH STREET", "BRISTOL", None)),
    ],
)
def test_split_address(address, expected):
    p = split_address(address)
    assert (
        p["house_number"],
        p["flat"],
        p["house_name"],
        p["street"],
        p["town"],
        p["postcode"],
    ) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ls6 2ab", "LS6 2AB"),
        ("SW1A1AA", "SW1A 1AA"),
        ("M1 4BT", "M1 4BT"),
        ("not a postcode", None),
        (None, None),
    ],
)
def test_normalise_postcode(raw, expected):
    assert normalise_postcode(raw) == expected


@pytest.mark.parametrize(
    ("text", "pence"),
    [
        ("£450,000", 45_000_000),
        ("450000.00", 45_000_000),
        ("£1,250,000", 125_000_000),
        ("POA", None),
        ("", None),
    ],
)
def test_parse_price(text, pence):
    assert parse_price_pounds(text) == pence


def test_raw_listing_rejects_bad_status_and_zero_price():
    with pytest.raises(ValueError):
        RawListing(
            source=Source.AGENT,
            source_id="A",
            feed_date=date(2025, 1, 1),
            address="1 A Rd",
            price_pence=1,
            status="let_agreed",
        )
    with pytest.raises(ValueError):
        RawListing(
            source=Source.AGENT,
            source_id="A",
            feed_date=date(2025, 1, 1),
            address="1 A Rd",
            price_pence=0,
        )


def test_jaro_winkler_known_values():
    assert jaro_winkler("MARTHA", "MARHTA") == pytest.approx(0.9611, abs=1e-4)
    assert jaro_winkler("DWAYNE", "DUANE") == pytest.approx(0.84, abs=1e-2)
    assert jaro_winkler("", "") == 0.0


@given(st.text(alphabet="ABCDEFGH ", max_size=12), st.text(alphabet="ABCDEFGH ", max_size=12))
def test_jaro_winkler_is_symmetric_and_bounded(a, b):
    score = jaro_winkler(a, b)
    assert 0.0 <= score <= 1.0
    assert score == pytest.approx(jaro_winkler(b, a))


@given(st.text(alphabet="ABCDEFGH", min_size=1, max_size=12))
def test_jaro_winkler_identity(a):
    assert jaro_winkler(a, a) == 1.0


def test_unit_key_treats_14a_and_flat_1_at_14_alike():
    assert unit_key(make(number="14A")) == unit_key(make(number="14", flat="1")) == ("14", "1")


def test_compare_levels_and_missing():
    a = make()
    b = make("nestwise:9", source=Source.NESTWISE, postcode=None, price=24_000_000, beds=4)
    levels = dict(
        zip(
            ("number", "unit", "name", "street", "town", "postcode", "beds", "price", "type"),
            compare(a, b).levels,
            strict=True,
        )
    )
    assert levels == {
        "number": 1,
        "unit": MISSING,
        "name": MISSING,
        "street": 3,
        "town": 3,
        "postcode": MISSING,
        "beds": 1,
        "price": 2,
        "type": 1,
    }


def test_cannot_link_rules():
    assert conflicts(make(number="14"), make(number="16"))
    assert conflicts(make(flat="1"), make(flat="2"))
    assert not conflicts(make(number="14"), make(number=None, name="ROSE COTTAGE"))


def test_union_find_and_constrained_split():
    uf = UnionFind()
    uf.union("a", "b")
    uf.union("b", "c")
    assert uf.find("a") == uf.find("c")

    listings = {"f1": make("f1", flat="1"), "f2": make("f2", flat="2"), "x": make("x")}
    # A weak bridge x-f2 chains two different flats together; the strongest edges win.
    groups, splits = cluster(listings, [("f1", "x", 20.0), ("x", "f2", 9.0)], listings)
    assert splits == 1
    assert sorted(sorted(g) for g in groups) == [["f1", "x"], ["f2"]]


def test_stable_ids_new_keep_merge_split():
    counter = iter(range(100, 200))

    def next_id():
        return f"P{next(counter):07d}"

    first = assign([{"a", "b"}, {"c"}], {}, next_id)
    assert {e for e, *_ in first.events} == {"new"}
    ids = first.entity_of

    merged = assign([{"a", "b", "c", "d"}], ids, next_id)
    assert merged.entity_of["d"] == ids["a"]  # oldest id survives
    assert ("merge", ids["a"], ids["c"]) in merged.events

    split = assign([{"a", "b", "d"}, {"c"}], merged.entity_of, next_id)
    assert split.entity_of["a"] == ids["a"]  # the bigger part keeps the id
    assert split.entity_of["c"] != ids["a"]
    assert any(e == "split" for e, *_ in split.events)


def test_survivorship_rules_and_provenance():
    agent = make("agent:1", source=Source.AGENT, beds=4, price=30_000_000, day=1)
    portal_a = make("homefinder:1", beds=3, price=28_500_000, day=4, postcode="LS6 2AB")
    portal_b = make(
        "nestwise:1", source=Source.NESTWISE, beds=3, price=28_500_000, day=4, postcode="LS6 2AB"
    )
    g = golden_record("P1", [agent, portal_a, portal_b], Settings().source_trust)
    assert g.bedrooms == 3  # majority beats a single trusted source
    assert g.asking_price_pence == 28_500_000  # newest observation wins
    assert g.provenance["asking_price"] == "nestwise:1"  # same day: more trusted portal
    assert g.address.startswith("14 HYDE PARK ROAD") and g.provenance["address"] == "agent:1"
    assert (g.first_seen, g.listing_count) == (date(2025, 11, 1), 3)


def test_golden_record_needs_listings():
    with pytest.raises(ValueError):
        golden_record("P1", [], Settings().source_trust)


def test_settings_validation():
    with pytest.raises(ValueError):
        Settings(match_threshold=2.0, review_threshold=5.0)


def test_to_listing_builds_id_and_type():
    raw = RawListing(
        source=Source.NESTWISE,
        source_id="N1",
        feed_date=date(2025, 11, 3),
        address="Flat 2, 14 Hyde Park Rd, Leeds",
        postcode="ls6 2ab",
        price_pence=15_000_000,
        property_type="SEMI DETACHED",
    )
    listing = to_listing(raw)
    assert listing.listing_id == "nestwise:N1"
    assert listing.property_type == PropertyType.SEMI
    assert listing.sector == "LS6 2"
