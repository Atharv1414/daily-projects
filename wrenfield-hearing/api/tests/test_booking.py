from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from wrenfield_hearing import reports
from wrenfield_hearing.booking import LONDON, Slot
from wrenfield_hearing.db import claims, migrate, visits
from wrenfield_hearing.errors import HoldExpired, NotFound, NotOffered, SlotTaken
from wrenfield_hearing.seed import seed

from .conftest import PERSON

MONDAY = date(2027, 1, 11)
TUESDAY = date(2027, 1, 12)


def book(desk, service="check", slot=None, key="key-00000001", follow_up=None):
    held, _ = desk.hold(service, slot or Slot(MONDAY, 36), key, follow_up)
    return desk.confirm(held["ref"], held["code"], PERSON)


def claimed(engine) -> int:
    with engine.connect() as conn:
        return conn.scalar(select(func.count()).select_from(claims))


def offered(desk, service, day) -> list[int]:
    return [t["start"] for t in desk.availability(service, day, 1)[0]["times"]]


def test_migrations_run_once(engine):
    assert migrate(engine) == []


def test_holding_takes_the_time_and_confirming_keeps_it(desk, engine):
    held, repeat = desk.hold("check", Slot(MONDAY, 36), "key-00000001")
    assert (held["status"], repeat) == ("held", False)
    assert 36 not in offered(desk, "check", MONDAY)
    booked = desk.confirm(held["ref"], held["code"], PERSON)
    assert booked["status"] == "booked"
    assert booked["hold_expires_at"] is None
    assert claimed(engine) == 6


def test_the_one_booth_is_the_limit(desk):
    book(desk)
    with pytest.raises(SlotTaken):
        desk.hold("check", Slot(MONDAY, 38), "key-00000002")


def test_a_repeated_request_gets_the_same_visit(desk, engine):
    first, _ = desk.hold("check", Slot(MONDAY, 36), "key-00000001")
    again, repeat = desk.hold("check", Slot(MONDAY, 36), "key-00000001")
    assert repeat
    assert again == first
    assert claimed(engine) == 6


def test_an_expired_hold_frees_the_time_for_the_next_person(desk, clock, engine):
    held, _ = desk.hold("check", Slot(MONDAY, 36), "key-00000001")
    clock.advance(minutes=10)
    assert 36 in offered(desk, "check", MONDAY)
    with pytest.raises(HoldExpired):
        desk.confirm(held["ref"], held["code"], PERSON)
    assert book(desk, key="key-00000002")["status"] == "booked"
    assert claimed(engine) == 6


def test_clearing_expired_holds_leaves_the_rest(desk, clock, engine):
    book(desk, slot=Slot(MONDAY, 36))
    desk.hold("check", Slot(MONDAY, 40), "key-00000002")
    clock.advance(minutes=11)
    desk.hold("check", Slot(MONDAY, 56), "key-00000003")
    assert desk.release_expired() == 0  # holding already cleared the old one
    assert claimed(engine) == 12


def test_confirming_twice_changes_nothing(desk):
    held, _ = desk.hold("check", Slot(MONDAY, 36), "key-00000001")
    first = desk.confirm(held["ref"], held["code"], PERSON)
    assert desk.confirm(held["ref"], held["code"], PERSON) == first


def test_fitting_books_both_visits_with_one_clinician(desk):
    visit = book(desk, "fitting", Slot(TUESDAY, 36), follow_up=Slot(date(2027, 1, 28), 40))
    assert visit["follow_up"]["service"] == "review"
    assert visit["follow_up"]["status"] == "booked"
    assert visit["follow_up"]["staff_id"] == visit["staff_id"] == 1


def test_fitting_is_all_or_nothing(desk, engine):
    review_day = date(2027, 1, 26)
    book(desk, "tinnitus", Slot(review_day, 36), key="key-00000009")
    before = claimed(engine)
    with pytest.raises(SlotTaken):
        # Odile is with someone at 09:00 that day, so the pair cannot both be kept.
        slot = Slot(TUESDAY, 36, staff_id=1)
        desk.hold("fitting", slot, "key-00000001", Slot(review_day, 36))
    assert claimed(engine) == before


@pytest.mark.parametrize("days", [13, 29])
def test_follow_up_must_be_two_to_four_weeks_later(desk, days):
    with pytest.raises(NotOffered, match="14 to 28 days"):
        later = Slot(TUESDAY + timedelta(days=days), 40)
        desk.hold("fitting", Slot(TUESDAY, 36), "key-00000001", later)


@pytest.mark.parametrize(
    ("service", "follow_up"),
    [("review", None), ("fitting", None), ("check", Slot(date(2027, 1, 28), 40)), ("nope", None)],
)
def test_visits_that_make_no_sense_are_refused(desk, service, follow_up):
    with pytest.raises(NotOffered):
        desk.hold(service, Slot(TUESDAY, 36), "key-00000001", follow_up)


def test_moving_frees_the_old_time(desk, engine):
    visit = book(desk)
    moved = desk.move(visit["ref"], visit["code"], Slot(MONDAY, 60))
    assert (moved["start"], moved["name"]) == (60, "Ada Finch")
    assert 36 in offered(desk, "check", MONDAY)
    assert claimed(engine) == 6


def test_moving_by_a_quarter_may_overlap_the_old_time(desk):
    visit = book(desk)
    assert desk.move(visit["ref"], visit["code"], Slot(MONDAY, 37))["start"] == 37


def test_a_failed_move_keeps_the_old_time(desk, engine):
    visit = book(desk)
    book(desk, slot=Slot(MONDAY, 60), key="key-00000002")
    with pytest.raises(SlotTaken):
        desk.move(visit["ref"], visit["code"], Slot(MONDAY, 60))
    assert desk.get(visit["ref"], visit["code"])["start"] == 36
    assert claimed(engine) == 12


def test_moving_a_fitting_too_far_from_its_review_is_refused(desk):
    visit = book(desk, "fitting", Slot(TUESDAY, 36), follow_up=Slot(date(2027, 1, 28), 40))
    with pytest.raises(NotOffered, match="14 to 28"):
        desk.move(visit["ref"], visit["code"], Slot(date(2027, 1, 18), 36))
    review = visit["follow_up"]
    with pytest.raises(NotOffered, match="14 to 28"):
        desk.move(review["ref"], review["code"], Slot(date(2027, 2, 15), 40))
    assert desk.move(review["ref"], review["code"], Slot(date(2027, 2, 1), 40))["start"] == 40


def test_cancelling_frees_the_time_and_forgets_the_person(desk, engine):
    visit = book(desk, "fitting", Slot(TUESDAY, 36), follow_up=Slot(date(2027, 1, 28), 40))
    done = desk.cancel(visit["ref"], visit["code"])
    assert (done["status"], done["follow_up"]["status"]) == ("cancelled", "cancelled")
    assert claimed(engine) == 0
    with engine.connect() as conn:
        rows = conn.execute(select(visits.c.name, visits.c.email, visits.c.phone)).all()
    assert rows == [(None, None, None)] * 2
    assert desk.cancel(visit["ref"], visit["code"])["status"] == "cancelled"


def test_a_wrong_code_and_a_wrong_reference_look_the_same(desk):
    visit = book(desk)
    messages = set()
    for ref, code in ((visit["ref"], "AAAAAAAA"), ("WHAAAAAA", visit["code"])):
        with pytest.raises(NotFound) as caught:
            desk.get(ref, code)
        messages.add(caught.value.message)
    assert len(messages) == 1


def test_same_day_visits_need_two_hours_notice(desk, clock):
    friday = date(2027, 1, 8)
    clock.time = datetime(2027, 1, 8, 9, 20, tzinfo=LONDON)
    assert offered(desk, "check", friday)[0] == 46  # 11:20 rounds up to 11:30
    with pytest.raises(NotOffered):
        desk.hold("check", Slot(friday, 44), "key-00000001")
    assert offered(desk, "check", friday - timedelta(days=1)) == []
    assert offered(desk, "check", friday + timedelta(days=120)) == []


def test_notice_is_measured_in_london_time_in_summer(desk, clock):
    clock.time = datetime.fromisoformat("2027-06-14T07:30:00+00:00")  # 08:30 in London
    assert offered(desk, "check", date(2027, 6, 14))[0] == 42


def test_report_counts_hours_and_stranded_quarters(desk, engine):
    book(desk, slot=Slot(MONDAY, 36, staff_id=1), key="key-00000001")
    book(desk, slot=Slot(MONDAY, 40, staff_id=1), key="key-00000002")  # one quarter after the last
    rows = {r["resource"]: r for r in reports.usage(engine, MONDAY, MONDAY)}
    assert rows["s1"] == {"resource": "s1", "visits": 2, "quarters": 6, "stranded": 1}
    assert rows["r1"]["stranded"] == 1


def test_trend_averages_the_days_so_far(desk, engine):
    book(desk, slot=Slot(MONDAY, 36), key="key-00000001")
    book(desk, slot=Slot(MONDAY, 60), key="key-00000002")
    book(desk, slot=Slot(TUESDAY, 36), key="key-00000003")
    rows = reports.trend(engine, MONDAY, TUESDAY)
    assert [(r["visits"], r["rolling"]) for r in rows] == [(2, 2.0), (1, 1.5)]


def test_seeding_is_repeatable_and_leaves_room(desk, engine):
    count = seed(desk, MONDAY, days=5)
    assert count > 15
    assert offered(desk, "check", MONDAY + timedelta(days=1))
    total = claimed(engine)
    seed(desk, MONDAY, days=0)
    assert claimed(engine) == total
