import re

import numpy as np
import pytest

from customs_model_quantisation.data import (
    CODE_WORDS,
    MAX_TEXT,
    MESSY,
    NEW_BRANDS,
    Mess,
    make_lines,
    training_lines,
)
from customs_model_quantisation.tariff import CODES, COUNTRIES, NO_ORIGIN
from customs_model_quantisation.vocab import (
    ANSWER_LENGTH,
    PAD,
    PROMPT_LENGTH,
    SEQUENCE_LENGTH,
    decode,
    prompts,
    sequences,
)

CLEAN = Mess(typo_rate=0, herring_rate=0)


def test_same_seed_same_lines():
    assert make_lines(50, 7) == make_lines(50, 7) != make_lines(50, 8)


def test_codes_are_six_digits_and_described():
    assert all(re.fullmatch(r"\d{6}", code) for code in CODES)
    assert set(CODE_WORDS) == set(CODES)


@pytest.mark.parametrize("lines", [make_lines(2000, 1), make_lines(2000, 1, MESSY)])
def test_every_line_fits_and_has_an_answer(lines):
    assert all(0 < len(x.text) <= MAX_TEXT for x in lines)
    assert all(len(x.answer) == ANSWER_LENGTH and x.code in CODES for x in lines)
    assert {x.origin for x in lines} == {*COUNTRIES, NO_ORIGIN}


def test_all_codes_turn_up():
    assert {x.code for x in make_lines(5000, 3)} == set(CODES)


def test_origin_is_only_given_when_the_line_states_it():
    for line in make_lines(500, 4, CLEAN):
        text = line.text.replace("bone china", "")
        named = [c for c, names in COUNTRIES.items() if any(n in text for n in names)]
        coded = re.search(r"coo (\w\w)$", line.text)
        found = coded[1].upper() if coded else (named[0] if named else NO_ORIGIN)
        assert line.origin == found, line.text


def test_big_sacks_of_tea_and_small_packs_get_different_codes():
    tea = [x for x in make_lines(8000, 5, CLEAN) if x.code.startswith("0902")]
    assert {x.code for x in tea if "sack" in x.text} == {"090220", "090240"}
    assert {x.code for x in tea if "packs" in x.text} == {"090210", "090230"}


def test_test_brands_are_never_trained_on():
    text = " ".join(x.text for x in training_lines(5000, 1))
    assert not any(brand in text for brand in NEW_BRANDS)


def test_prompts_are_padded_on_the_left():
    row = prompts(["ab"])[0]
    assert len(row) == PROMPT_LENGTH
    assert decode(row[None])[0].lstrip(PAD) == "ab\x01"


def test_unknown_letters_and_long_lines_are_survived():
    assert prompts(["é" * 500]).shape == (1, PROMPT_LENGTH)
    assert prompts([]).shape == (0, PROMPT_LENGTH)


def test_sequences_end_with_the_answer():
    lines = make_lines(5, 1)
    rows = sequences(lines)
    assert rows.shape == (5, SEQUENCE_LENGTH)
    assert decode(rows[:, PROMPT_LENGTH:]) == [x.answer for x in lines]
    assert rows.dtype == np.int64
