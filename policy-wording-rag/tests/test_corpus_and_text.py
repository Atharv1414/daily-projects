from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from policy_wording_rag.corpus import (
    FACTS,
    VERSIONS,
    build_corpus,
    in_force,
    read_markdown,
    write_markdown,
)
from policy_wording_rag.temporal import find_loss_date
from policy_wording_rag.text import expand, quantities, sentences, stem, tokens


def test_every_fact_value_is_stated_in_its_clause_for_every_version():
    clauses = {c.cid: c for c in build_corpus()}
    for fact in FACTS:
        for v in VERSIONS:
            assert fact.value_for(v.code) in clauses[f"{v.code}§{fact.clause}"].text


def test_versions_are_contiguous_and_do_not_overlap():
    for a, b in zip(VERSIONS, VERSIONS[1:], strict=False):
        assert (b.effective_from - a.effective_to).days == 1


def test_clauses_added_later_only_appear_from_their_edition():
    cids = {c.cid for c in build_corpus()}
    assert "LHI-HOME-2024§6.5" not in cids
    assert "LHI-HOME-2025§6.5" in cids
    assert "LHI-HOME-2025§4.8" not in cids
    assert "LHI-HOME-2026§4.8" in cids


@pytest.mark.parametrize(
    ("day", "code"),
    [
        (date(2023, 4, 1), "LHI-HOME-2023"),
        (date(2024, 3, 31), "LHI-HOME-2023"),
        (date(2024, 4, 1), "LHI-HOME-2024"),
        (date(2026, 1, 31), "LHI-HOME-2025"),
        (date(2026, 2, 1), "LHI-HOME-2026"),
        (date(2030, 1, 1), "LHI-HOME-2026"),
    ],
)
def test_in_force_uses_inclusive_boundaries(day, code):
    assert in_force(day).code == code


def test_nothing_in_force_before_first_edition():
    assert in_force(date(2023, 3, 31)) is None


@given(st.dates(min_value=date(2023, 4, 1), max_value=date(2035, 12, 31)))
def test_exactly_one_edition_covers_any_day_after_launch(day):
    assert sum(v.covers(day) for v in VERSIONS) == 1


def test_markdown_round_trip(tmp_path):
    write_markdown(tmp_path)
    parsed = [c for f in sorted(tmp_path.glob("*.md")) for c in read_markdown(f)]
    assert {(c.cid, c.section, c.title, c.text) for c in parsed} == {
        (c.cid, c.section, c.title, c.text) for c in build_corpus()
    }


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("on 3 March 2025", date(2025, 3, 3)),
        ("on 03/04/2025", date(2025, 4, 3)),
        ("on 2024-11-12", date(2024, 11, 12)),
        ("in June 2024", date(2024, 6, 15)),
        ("on March 5th, 2026", date(2026, 3, 5)),
        ("the 21st of Sept 2023", date(2023, 9, 21)),
    ],
)
def test_find_loss_date_formats(text, expected):
    assert find_loss_date(f"Something happened {text}, what now?").day == expected


def test_find_loss_date_ignores_impossible_dates_and_absent_ones():
    assert find_loss_date("on 31/02/2025") is None
    assert find_loss_date("What is the excess?") is None


def test_quantities_do_not_swallow_trailing_commas():
    assert quantities("is £2,000, unless listed; 45 days and 55 mph") == [
        "£2,000",
        "45 days",
        "55 mph",
    ]


def test_stemmer_and_stopwords():
    assert stem("leaking") == "leak"
    assert stem("claims") == "claim"
    assert "the" not in tokens("the burst pipe")
    assert sentences("One. Two here. three") == ["One.", "Two here. three"]


def test_glossary_expands_lay_words():
    assert "bicycle" in expand("my bike was stolen")
    assert expand("nothing to add") == "nothing to add"
