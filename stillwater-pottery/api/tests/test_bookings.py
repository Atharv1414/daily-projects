"""Bookings: capacity, idempotency, cancellation and the rules around them."""

from __future__ import annotations

import pytest

from stillwater_api.errors import (
    CapacityError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from stillwater_api.repository import new_reference

GLAZE_FIRING = "walter-20270120"
BISQUE_FIRING = "beatrice-20270125"


def request_(member="SW-0421", litres=10.0, pieces=3, glaze_ids=(), note=""):
    return {
        "member": member,
        "litres": litres,
        "pieces": pieces,
        "glaze_ids": list(glaze_ids),
        "note": note,
    }


def test_a_booking_takes_space_out_of_the_firing(studio, database):
    booking, replayed = studio.book(GLAZE_FIRING, request_(litres=12), "key-000001")
    assert not replayed
    assert booking["reference"].startswith("SF-")
    firing = database["firings"].find_one({"_id": GLAZE_FIRING})
    assert firing["booked_litres"] == 12
    assert firing["remaining_litres"] == 208
    assert len(firing["bookings"]) == 1


def test_capacity_always_adds_up(studio, database):
    for index, member in enumerate(["SW-0421", "SW-0599", "SW-0712"]):
        studio.book(GLAZE_FIRING, request_(member=member, litres=20), f"key-{index:06d}")
    firing = database["firings"].find_one({"_id": GLAZE_FIRING})
    assert firing["booked_litres"] + firing["remaining_litres"] == firing["capacity_litres"]
    assert firing["booked_litres"] == 60


def test_a_firing_cannot_be_overbooked(studio):
    for index in range(8):  # 8 x 25 litres = 200 of Walter's 220
        studio.book(
            GLAZE_FIRING, request_(member=f"SW-{1000 + index}", litres=25), f"key-{index:06d}"
        )
    with pytest.raises(CapacityError, match="only 20 litres left"):
        studio.book(GLAZE_FIRING, request_(member="SW-2000", litres=25), "key-999999")


def test_a_member_may_not_book_twice_in_one_firing(studio):
    studio.book(GLAZE_FIRING, request_(litres=5), "key-000001")
    with pytest.raises(ConflictError, match="already has space"):
        studio.book(GLAZE_FIRING, request_(litres=5), "key-000002")


def test_a_member_cannot_take_more_than_their_share(studio, contract):
    limit = contract.booking.max_litres_per_member_per_firing
    with pytest.raises(CapacityError, match="up to"):
        studio.book(GLAZE_FIRING, request_(litres=limit + 1), "key-000001")


def test_replaying_the_same_key_returns_the_same_booking(studio, database):
    first, replayed_first = studio.book(GLAZE_FIRING, request_(litres=9), "idem-key-1")
    second, replayed_second = studio.book(GLAZE_FIRING, request_(litres=9), "idem-key-1")
    assert not replayed_first and replayed_second
    assert first["reference"] == second["reference"]
    firing = database["firings"].find_one({"_id": GLAZE_FIRING})
    assert firing["booked_litres"] == 9, "a replay must not take the space twice"


def test_a_short_idempotency_key_is_refused(studio):
    with pytest.raises(ValidationError, match="Idempotency-Key"):
        studio.book(GLAZE_FIRING, request_(), "short")


def test_a_member_reference_must_look_like_one(studio):
    with pytest.raises(ValidationError, match="SW-0421"):
        studio.book(GLAZE_FIRING, request_(member="MEMBER ONE"), "key-000001")


def test_a_closed_firing_takes_no_more_work(studio, database):
    database["firings"].update_one({"_id": GLAZE_FIRING}, {"$set": {"status": "firing"}})
    with pytest.raises(ConflictError, match="no longer being filled"):
        studio.book(GLAZE_FIRING, request_(), "key-000001")


def test_an_unknown_firing_is_not_found(studio):
    with pytest.raises(NotFoundError):
        studio.book("walter-19990101", request_(), "key-000001")


def test_glazes_must_be_rated_for_the_cone(studio):
    with pytest.raises(ValidationError, match="not rated for cone 6"):
        studio.book(GLAZE_FIRING, request_(glaze_ids=["tenmoku-none"]), "key-000001")


def test_a_bisque_firing_takes_no_glazes(studio, database):
    firing = database["firings"].find_one({"type": "bisque", "status": "open"})
    with pytest.raises(ValidationError, match="unglazed"):
        studio.book(firing["_id"], request_(glaze_ids=["celadon-none"]), "key-000001")


def test_an_invented_glaze_is_refused(studio):
    with pytest.raises(ValidationError, match="no glaze called"):
        studio.book(GLAZE_FIRING, request_(glaze_ids=["unicorn-tears"]), "key-000001")


def test_glazes_rated_for_the_cone_are_accepted(studio):
    booking, _ = studio.book(
        GLAZE_FIRING, request_(glaze_ids=["celadon-none", "satin-white-cobalt"]), "key-000001"
    )
    assert booking["glaze_ids"] == ["celadon-none", "satin-white-cobalt"]


def test_cancelling_gives_the_space_back(studio, database):
    booking, _ = studio.book(GLAZE_FIRING, request_(litres=15), "key-000001")
    released = studio.cancel(booking["reference"])
    assert released["litres"] == 15
    firing = database["firings"].find_one({"_id": GLAZE_FIRING})
    assert firing["booked_litres"] == 0
    assert firing["remaining_litres"] == firing["capacity_litres"]
    assert firing["bookings"] == []


def test_cancelling_lets_the_member_book_again(studio):
    booking, _ = studio.book(GLAZE_FIRING, request_(litres=5), "key-000001")
    studio.cancel(booking["reference"])
    again, _ = studio.book(GLAZE_FIRING, request_(litres=8), "key-000002")
    assert again["reference"] != booking["reference"]


def test_cancelling_nonsense_is_refused(studio):
    with pytest.raises(ValidationError, match="SF-"):
        studio.cancel("nope")
    with pytest.raises(NotFoundError):
        studio.cancel("SF-ZZZZZZ")


def test_a_firing_in_progress_cannot_be_cancelled_online(studio, database):
    booking, _ = studio.book(GLAZE_FIRING, request_(), "key-000001")
    database["firings"].update_one({"_id": GLAZE_FIRING}, {"$set": {"status": "cooling"}})
    with pytest.raises(ConflictError, match="ring the studio"):
        studio.cancel(booking["reference"])


def test_references_are_readable_and_unambiguous():
    references = {new_reference() for _ in range(200)}
    assert len(references) > 190  # collisions are possible but must be rare
    for reference in references:
        assert reference.startswith("SF-") and len(reference) == 9
        assert not set(reference[3:]) & set("OI01")  # no characters that read as each other


def test_the_diary_lists_open_firings_in_date_order(studio):
    firings = studio.firings()
    assert firings
    assert [firing["starts_at"] for firing in firings] == sorted(
        firing["starts_at"] for firing in firings
    )
    assert {firing["status"] for firing in firings} == {"open"}
    assert firings[0]["kiln_name"] in {"Beatrice", "Walter", "The Nook"}


def test_the_diary_can_be_filtered(studio):
    nook = studio.firings(kiln_id="nook")
    assert nook and all(firing["kiln_id"] == "nook" for firing in nook)
    stoneware = studio.firings(cone="9")
    assert stoneware and all(firing["cone"] == "9" for firing in stoneware)
