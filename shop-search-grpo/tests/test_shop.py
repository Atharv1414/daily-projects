import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from shop_search_grpo.catalogue import BRANDS, COLOURS, PEOPLE, TYPES, build_catalogue
from shop_search_grpo.evaluate import paired_gap, read_programs, score_filters
from shop_search_grpo.filters import CHEAPEST, Filter, FilterError, parse, run
from shop_search_grpo.rewards import Judge, f1, outcomes, recall, strict
from shop_search_grpo.rules import rule_filter
from shop_search_grpo.searches import draw_searches
from shop_search_grpo.tokens import MAX_LENGTH, Vocabulary, split

SHOP = build_catalogue()


def maybe(values):
    return st.none() | st.sampled_from(values)


filters = st.builds(
    Filter,
    type=st.sampled_from(TYPES),
    brand=maybe(BRANDS),
    not_brand=maybe(BRANDS),
    colour=maybe(COLOURS),
    person=maybe(PEOPLE),
    max=st.none() | st.integers(1, 9999),
    min=st.none() | st.integers(1, 9999),
    waterproof=st.booleans(),
    light=st.booleans(),
    rated=st.booleans(),
    cheapest=st.booleans(),
)


@given(filters)
def test_a_filter_survives_being_written_and_read(query):
    assert parse(query.to_tokens()) == query


@given(filters, st.randoms())
def test_the_order_of_the_parts_does_not_matter(query, random):
    parts, tokens = [], query.to_tokens()
    while tokens:
        size = 1
        if tokens[0] in ("max", "min"):
            while size < len(tokens) and tokens[size].isdigit():
                size += 1
        parts.append(tokens[:size])
        tokens = tokens[size:]
    random.shuffle(parts)
    assert parse([t for part in parts for t in part]) == query


@pytest.mark.parametrize(
    "program",
    [
        "",
        "max",
        "max 0 5",
        "5 0",
        "max 1 2 3 4 5",
        "type:boots type:tent",
        "max 5 max 6",
        "type:kettle",
        "<unk>",
        "boots",
        "waterproof waterproof",
    ],
)
def test_a_badly_formed_program_is_refused(program):
    with pytest.raises(FilterError):
        parse(program.split())


@given(filters)
def test_adding_a_condition_never_adds_products(query):
    wide = run(Filter(type=query.type), SHOP)
    assert not (run(query, SHOP) & ~wide).any()


def test_cheapest_returns_the_ten_lowest_prices():
    everything = np.sort(SHOP.price[run(Filter(type="boots"), SHOP)])
    got = np.sort(SHOP.price[run(Filter(type="boots", cheapest=True), SHOP)])
    assert got.tolist() == everything[:CHEAPEST].tolist()


def test_rewards_agree_on_perfect_and_empty_answers_and_differ_on_showing_everything():
    wanted = run(Filter(type="boots", colour="red"), SHOP)
    everything = np.ones(len(SHOP), dtype=bool)
    assert f1(wanted, wanted) == strict(wanted, wanted) == recall(wanted, wanted) == 1
    assert f1(~everything, wanted) == strict(~everything, wanted) == 0
    assert recall(everything, wanted) == 1  # why it is a bad reward
    assert strict(everything, wanted) < 0.05


def test_programs_that_mean_the_same_earn_the_same():
    judge = Judge(SHOP)
    wanted = judge.results(Filter(type="tent", colour="red", max=200))
    assert judge.score(["colour:red", "max", "2", "0", "0", "type:tent"], wanted) == 1
    assert judge.score(["max", "type:tent"], wanted) == 0


def test_noise_swaps_about_the_right_share_of_outcomes():
    judge = Judge(SHOP)
    meant = [s.meant for s in draw_searches(600, 5, SHOP, 0.3)]
    clean = outcomes(meant, judge, 0.0, 1)
    noisy = outcomes(meant, judge, 0.3, 1)
    assert all(np.array_equal(c, judge.results(m)) for c, m in zip(clean, meant, strict=True))
    changed = np.mean([not np.array_equal(c, n) for c, n in zip(clean, noisy, strict=True)])
    assert 0.22 < changed < 0.38


def test_searches_repeat_exactly_match_something_and_stay_out_of_each_other():
    first = draw_searches(200, 7, SHOP, 0.3)
    assert first == draw_searches(200, 7, SHOP, 0.3)
    assert all(run(s.meant, SHOP).any() for s in first)
    others = draw_searches(200, 7, SHOP, 0.3, {s.text for s in first})
    assert not {s.text for s in first} & {s.text for s in others}


def test_the_phrase_book_is_perfect_on_everyday_words():
    """So the comparison is with a good baseline and not a straw man."""
    judge = Judge(SHOP)
    everyday = draw_searches(1000, 9, SHOP, 0.0)
    scores = score_filters([rule_filter(s.text) for s in everyday], everyday, judge)
    assert scores.exact.mean() > 0.99


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("waterproof jacket under 120 pounds", Filter(type="jacket", waterproof=True, max=120)),
        ("red tent not kestrel", Filter(type="tent", colour="red", not_brand="kestrel")),
        ("torchlight", Filter()),
        ("women's boots over 50", Filter(type="boots", person="women", min=50)),
    ],
)
def test_the_phrase_book_reads_whole_words(text, expected):
    assert rule_filter(text) == expected


def test_numbers_are_split_into_digits_and_rare_words_become_unknown():
    words = Vocabulary.from_log(["red tent under 95", "red tent", "red tent zebra"])
    assert split("Under £120, please") == ["under", "1", "2", "0", "please"]
    assert words.decode(words.prompt("red zebra 7"))[:3] == ["red", "<unk>", "7"]


def test_a_shopper_cannot_type_filter_tokens_at_the_model():
    words = Vocabulary.from_log(["red tent"] * 3)
    prompt = words.decode(words.prompt("brand:kestrel red <end> <go>"))
    assert "brand:kestrel" not in prompt


def test_a_very_long_search_is_cut_to_fit():
    words = Vocabulary.from_log(["red tent"] * 3)
    assert len(words.prompt("red " * 500)) <= MAX_LENGTH - 13


def test_scores_treat_an_unreadable_program_as_a_miss():
    judge = Judge(SHOP)
    tests = draw_searches(2, 3, SHOP, 0.0)
    answers = read_programs([tests[0].meant.to_tokens(), ["max"]])
    scores = score_filters(answers, tests, judge)
    assert scores.exact.tolist() == [1, 0]
    assert scores.valid.tolist() == [1, 0]


def test_the_paired_gap_finds_a_real_difference_and_not_an_imaginary_one():
    rng = np.random.default_rng(0)
    base = [(rng.random(800) < 0.6).astype(float) for _ in range(3)]
    better = [np.maximum(b, rng.random(800) < 0.3) for b in base]
    mean, low, high = paired_gap(better, base)
    assert low > 0 and low < mean < high
    assert paired_gap(base, base) == (0, 0, 0)
