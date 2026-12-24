"""The odds, the search words, the seed data and the booking rule."""

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from patchwell_repairs.catalogue import ITEMS, SKILLS
from patchwell_repairs.evaluate import best_possible, compare_allocation, compare_odds
from patchwell_repairs.ledger import words
from patchwell_repairs.notes import NOTES
from patchwell_repairs.odds import odds
from patchwell_repairs.seed import ledger_entries, next_saturday, session_slots


@given(st.integers(0, 400), st.integers(0, 400), st.floats(0.02, 0.98))
def test_odds_stay_between_the_prior_and_the_record(fixed, failed, centre):
    tried = fixed + failed
    result = odds(fixed, tried, centre)
    assert 0 <= result.low <= result.chance <= result.high <= 1
    ends = sorted([centre, fixed / tried if tried else centre])
    assert ends[0] - 1e-9 <= result.chance <= ends[1] + 1e-9


def test_two_out_of_two_is_not_a_certainty():
    assert odds(2, 2, 0.6).chance == pytest.approx(0.68)
    assert odds(200, 200, 0.6).chance > 0.98


def test_more_evidence_narrows_the_interval():
    few, many = odds(7, 10, 0.7), odds(700, 1000, 0.7)
    assert many.high - many.low < (few.high - few.low) / 4


def test_impossible_records_are_refused():
    with pytest.raises(ValueError):
        odds(3, 2, 0.5)


def test_words_drop_filler_and_punctuation():
    assert words("It's the Fuse. Fuse, had gone!") == ["fuse", "gone"]
    assert words("") == []


@given(st.text(max_size=80))
def test_words_are_plain_letters_and_digits(text):
    assert all(w.isascii() and w.isalnum() for w in words(text))


def test_catalogue_is_consistent():
    for item in ITEMS:
        assert item.skill in SKILLS
        assert len({p.id for p in item.parts}) == len(item.parts)
        assert sum(p.share for p in item.parts) == pytest.approx(1)


def test_every_part_has_notes_of_every_kind():
    assert set(NOTES) == {(item.id, part.id) for item in ITEMS for part in item.parts}
    for fixes, advice, beyond in NOTES.values():
        assert fixes and advice and beyond


def test_seed_is_repeatable_and_realistic():
    a = ledger_entries(date(2027, 1, 9))
    assert a == ledger_entries(date(2027, 1, 9))
    assert 1300 < len(a) < 2100
    assert max(e["date"] for e in a) < "2027-01-09"
    assert len({e["_id"] for e in a}) == len(a)


@pytest.mark.parametrize(
    ("today", "expected"), [("2027-01-09", "2027-01-09"), ("2027-01-10", "2027-01-16")]
)
def test_next_saturday(today, expected):
    assert next_saturday(date.fromisoformat(today)).isoformat() == expected


def test_least_flexible_first_serves_more_people():
    result = compare_allocation(30, runs=200)
    assert result["first"] < result["least_flexible"] <= result["best"]


def test_best_possible_finds_the_rearrangement():
    # Both could go to Ifeoma. Only she can take the radio, so the lamp has to go to Des.
    demand = [("electrics", "10:00"), ("electronics", "10:00")]
    assert best_possible(demand, ("Des", "Ifeoma")) == 2


def test_shrinkage_helps_most_when_history_is_short():
    result = compare_odds(4, seeds=10)
    assert result["shrunk part rate"] < result["item rate"]
    assert result["shrunk part rate"] < result["raw part rate"]


def test_slots_say_how_flexible_their_repairer_is():
    slots = session_slots(date(2027, 1, 9), ("Des", "Sunil"))
    assert {(s["repairer"], s["flex"]) for s in slots} == {("Des", 1), ("Sunil", 3)}
    assert len({s["_id"] for s in slots}) == 12
