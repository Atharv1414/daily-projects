import pytest
from hypothesis import given
from hypothesis import strategies as st

from loyalty_data_erasure.identifiers import (
    Kind,
    find,
    introduced,
    normalise_card,
    normalise_email,
    normalise_phone,
    redact,
)


@pytest.mark.parametrize(
    "text",
    ["07700 900123", "+447700900123", "+44 7700 900 123", "0044 7700900123", "07700-900-123"],
)
def test_every_spelling_of_a_mobile_is_one_number(text):
    assert normalise_phone(text) == "+447700900123"


@pytest.mark.parametrize("text", ["01132 496000", "0770090012", "077009001234", "", "hello"])
def test_other_numbers_are_not_mobiles(text):
    assert normalise_phone(text) is None


def test_emails_are_trimmed_and_lowered_but_tags_stay():
    assert normalise_email("  Ann.Archer+Shop@Mail.Example ") == "ann.archer+shop@mail.example"
    assert normalise_email("ann at mail.example") is None


def test_cards_with_and_without_spaces():
    assert normalise_card("9826 0000-0000 0001") == "9826000000000001"
    assert normalise_card("4111 1111 1111 1111") is None


def test_find_sees_identifiers_inside_sentences():
    text = "Mail ann@mail.example. Card 9826 0000 0000 0001, phone (07700 900001)."
    assert [(kind, value) for kind, value, _ in find(text)] == [
        (Kind.EMAIL, "ann@mail.example"),
        (Kind.CARD, "9826000000000001"),
        (Kind.PHONE, "+447700900001"),
    ]


def test_redact_removes_names_whole_and_in_part():
    text = "Hello, Ann Archer here. ann called; Anna did not. ann@mail.example"
    assert redact(text, introduced(text)) == (
        "Hello, [name] here. [name] called; Anna did not. [email]"
    )


local = st.from_regex(r"[a-z][a-z0-9]{0,8}(\.[a-z0-9]{1,6})?", fullmatch=True)


@given(local, st.integers(0, 10**9 - 1), st.integers(0, 10**12 - 1), st.sampled_from(" ,;()\n"))
def test_nothing_that_redact_leaves_can_be_found_again(name, phone, card, gap):
    text = gap.join(["see", f"{name}@mail.example", f"07{phone:09d}", f"9826{card:012d}", "end"])
    assert len(list(find(text))) == 3
    assert not list(find(redact(text)))
