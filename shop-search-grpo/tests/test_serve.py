"""The shipped model, in NumPy. No PyTorch is needed."""

import numpy as np
import pytest

from shop_search_grpo.catalogue import build_catalogue
from shop_search_grpo.cli import main
from shop_search_grpo.filters import Filter, FilterError, parse, run
from shop_search_grpo.rules import rule_filter
from shop_search_grpo.searches import draw_searches
from shop_search_grpo.serve import WEIGHTS, SearchService

SHOP = build_catalogue()


@pytest.fixture(scope="module")
def service():
    return SearchService.load(SHOP)


def test_it_understands_loose_words_that_were_never_labelled(service):
    answer = service.search("stompers anything but kestrel for the rain")
    assert answer.source == "model"
    assert answer.filter == Filter(type="boots", not_brand="kestrel", waterproof=True)
    assert rule_filter("stompers anything but kestrel for the rain").type is None


def test_it_beats_the_phrase_book_on_new_searches(service):
    tests = draw_searches(300, 4242, SHOP, 0.35)
    model = np.mean(
        [
            np.array_equal(service.search(s.text).products, run(s.meant, SHOP).nonzero()[0])
            for s in tests
        ]
    )
    book = np.mean(
        [np.array_equal(run(rule_filter(s.text), SHOP), run(s.meant, SHOP)) for s in tests]
    )
    assert model > book + 0.3


def test_an_unsure_model_hands_over_to_the_phrase_book(service):
    careful = SearchService(service.model, service.words, SHOP, least_confidence=1.01)
    answer = careful.search("red tent under 200")
    assert answer.source == "phrase book"
    assert answer.filter == Filter(type="tent", colour="red", max=200)


def test_confidence_is_a_probability_and_the_answer_does_not_change(service):
    first, second = (service.search("navy fleece for him") for _ in range(2))
    assert 0 <= first.confidence <= 1
    assert first.filter == second.filter
    assert first.chips == ["type: fleece", "colour: blue", "person: men"]


def test_a_price_is_always_one_the_shopper_typed(service):
    free = SearchService(service.model, service.words, SHOP, typed_numbers_only=False)
    invented = 0
    for s in draw_searches(400, 99, SHOP, 0.35):
        for who in (service, free):
            program, _ = who.write(s.text)
            try:
                query = parse(program)
            except FilterError:
                continue
            made_up = {str(n) for n in (query.max, query.min) if n} - set(s.text.split())
            if who is service:
                assert not made_up
            else:
                invented += bool(made_up)
    assert invented > 0  # without the limit it does happen, so the limit is doing something


def test_it_does_not_guess_when_most_words_are_new(service):
    answer = service.search("something nice for a picnic")
    assert answer.source == "not understood"
    assert "picnic" in answer.unknown
    assert len(answer.products) == 0


@pytest.mark.parametrize("text", ["", "   "])
def test_an_empty_search_is_refused(service, text):
    with pytest.raises(ValueError, match="Type something"):
        service.search(text)


@pytest.mark.parametrize("text", ["zzz qqq", "x " * 400, "💥", "99999999999", "max min max"])
def test_nonsense_never_crashes_it(service, text):
    assert service.search(text).products.dtype.kind == "i"


def test_the_weights_are_small_enough_to_commit():
    assert WEIGHTS.stat().st_size < 1_000_000


def test_the_command_line_shows_filters_and_products(capsys):
    assert main(["search", "scarlet", "anorak", "for", "my", "wife"]) == 0
    shown = capsys.readouterr().out
    assert "type: jacket" in shown and "colour: red" in shown and "person: women" in shown
    assert main(["search", " "]) == 2
