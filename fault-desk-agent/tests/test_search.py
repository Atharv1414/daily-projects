import pytest
from hypothesis import given
from hypothesis import strategies as st

from fault_desk_agent import evals
from fault_desk_agent.catalogue import load
from fault_desk_agent.questions import DEVELOPMENT, HELD_OUT
from fault_desk_agent.search import ToolIndex, stem, words

INDEX = ToolIndex(load())


def names(query: str) -> list[str]:
    return [t.name for t, _ in INDEX.search(query)]


@pytest.mark.parametrize(
    ("query", "tool"),
    [
        ("roll back a configuration change", "roll_back_change"),
        ("mains and battery at the site", "get_site_power"),
        ("wireless interference", "get_wifi_radio"),
        ("undo a configuration change", "roll_back_change"),
    ],
)
def test_plain_questions_find_the_tool_first(query, tool):
    assert names(query)[0] == tool


def test_nothing_in_common_finds_nothing():
    assert INDEX.search("zebra quixotic") == []
    assert INDEX.search("the of and") == []


def test_endings_are_joined_but_short_words_are_left_alone():
    assert stem("terminals") == stem("terminal")
    assert stem("bus") == "bus"
    assert words("Is the ONT offline?") == ["ont", "offline"]


@given(st.text(max_size=80))
def test_any_text_gives_a_short_sorted_repeatable_answer(query):
    found = INDEX.search(query)
    scores = [s for _, s in found]
    assert len(found) <= 5
    assert scores == sorted(scores, reverse=True)
    assert found == INDEX.search(query)


def test_every_question_names_real_tools_and_the_sets_do_not_overlap():
    real = {t.name for t in load()}
    for _, right in DEVELOPMENT + HELD_OUT:
        assert set(right) <= real
    assert not {q for q, _ in DEVELOPMENT} & {q for q, _ in HELD_OUT}


def test_search_quality_does_not_slip():
    assert evals.recall("BM25 by field", "held out").at_5 >= 0.8


def test_the_jargon_list_looks_good_only_where_it_was_adjusted():
    """The reason it is switched off. If this ever fails, look at it again."""
    jargon, plain = "BM25 by field + jargon", "plain BM25"
    development = evals.difference(
        evals.recall(jargon, "development"), evals.recall(plain, "development")
    )
    held_out = evals.difference(evals.recall(jargon, "held out"), evals.recall(plain, "held out"))
    assert development[0] > 0.2
    assert held_out[0] <= 0
