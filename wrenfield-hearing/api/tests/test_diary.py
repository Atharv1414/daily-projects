"""The free-time rules, with no database."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from wrenfield_hearing import clinic, contract, diary

MONDAY = date(2027, 1, 11)


def starts(service, day, taken=(), **kwargs):
    return [o.start for o in diary.options(clinic.SERVICES[service], day, taken, **kwargs)]


def test_contract_file_is_up_to_date():
    path = Path(__file__).parents[2] / "contract" / "contract.json"
    assert json.loads(path.read_text()) == json.loads(json.dumps(contract.build()))


def test_two_clinicians_cannot_share_the_booth():
    busy = diary.claims_for(MONDAY, 36, 3, staff_id=1, room_id=1)
    assert 36 not in starts("check", MONDAY, busy)
    assert 39 in starts("check", MONDAY, busy)


def test_nobody_works_through_lunch():
    for person in clinic.STAFF:
        for option in diary.options(clinic.SERVICES["check"], MONDAY, [], staff_id=person.id):
            assert option.start + 3 <= person.lunch[0] or option.start >= person.lunch[1]


def test_lighter_day_is_offered_first():
    busy = diary.claims_for(MONDAY, 60, 4, staff_id=1, room_id=2)
    assert diary.options(clinic.SERVICES["check"], MONDAY, busy)[0].staff_id == 3
    assert diary.options(clinic.SERVICES["check"], MONDAY, [])[0].staff_id == 1


@pytest.mark.parametrize("day", [date(2027, 1, 10), date(2027, 1, 1), date(2026, 12, 25)])
def test_closed_days_offer_nothing(day):
    assert starts("check", day) == []


def test_claims_come_in_primary_key_order():
    claims = diary.claims_for(MONDAY, 40, 3, staff_id=2, room_id=1)
    assert claims == sorted(claims)
    assert len(claims) == 6


def test_quarters_read_as_clock_times():
    assert [clinic.clock_text(q) for q in (0, 36, 53, 95)] == ["00:00", "09:00", "13:15", "23:45"]


bookings = st.lists(
    st.tuples(st.sampled_from([c for c in clinic.SERVICES]), st.integers(0, 5), st.integers(0, 40)),
    max_size=30,
)


@given(bookings)
def test_taking_what_is_offered_never_clashes(requests):
    """However visits are chosen from what is offered, nothing overlaps or breaks the rota."""
    taken: list[diary.Claim] = []
    for code, weekday, pick in requests:
        service = clinic.SERVICES[code]
        day = MONDAY + timedelta(days=weekday)
        choices = diary.options(service, day, taken)
        if not choices:
            continue
        o = choices[pick % len(choices)]
        person = clinic.STAFF_BY_ID[o.staff_id]
        first, last = person.rota[weekday]
        assert first <= o.start and o.start + service.quarters <= last
        assert service.skill in person.skills
        assert clinic.ROOMS_BY_ID[o.room_id].kind in service.room_kinds
        taken += diary.claims_for(day, o.start, service.quarters, o.staff_id, o.room_id)
        assert len(taken) == len(set(taken))
