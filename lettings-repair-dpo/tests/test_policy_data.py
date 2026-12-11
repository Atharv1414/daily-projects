import random

import pytest

from lettings_repair_dpo.data import (
    SAFETY,
    build_dataset,
    build_history,
    clean_reply,
    flaw_probabilities,
    make_report,
)
from lettings_repair_dpo.policy import (
    HEATING_SEASON,
    ISSUES,
    MONTHS,
    required_safety,
    required_tier,
)
from lettings_repair_dpo.reviewer import review


@pytest.mark.parametrize(
    ("issue", "month", "tier"),
    [
        ("no_heating", "january", "emergency"),
        ("no_heating", "october", "emergency"),
        ("no_heating", "july", "urgent"),
        ("no_heating", "april", "urgent"),
        ("gas_smell", "july", "emergency"),
        ("leaking_tap", "december", "routine"),
        ("damp_mould", "march", "urgent"),
    ],
)
def test_required_tier_follows_the_heating_season(issue, month, tier):
    assert required_tier(issue, month) == tier


def test_heating_season_is_october_to_march():
    assert {m for m in MONTHS if m in HEATING_SEASON} == {
        "october",
        "november",
        "december",
        "january",
        "february",
        "march",
    }


def test_unknown_month_is_rejected():
    with pytest.raises(ValueError):
        required_tier("no_heating", "smarch")


def test_only_dangerous_issues_need_safety_advice():
    assert {k for k in ISSUES if required_safety(k)} == {"gas_smell", "flooding", "sparking_socket"}


def test_dataset_is_reproducible_and_splits_are_separate():
    a = build_dataset(n_train=200, n_test=50, n_para=50, seed=3)
    b = build_dataset(n_train=200, n_test=50, n_para=50, seed=3)
    assert [e.sent for e in a.train] == [e.sent for e in b.train]
    train_texts = {e.report.text for e in a.train}
    assert not train_texts & {r.text for r in a.test_id}
    assert all(r.paraphrase for r in a.test_para)


def test_clean_replies_always_pass_review():
    rng = random.Random(0)
    for i in range(300):
        report = make_report(rng, i, "t")
        assert review(report, clean_reply(report, rng)).passed


def test_flawed_replies_fail_and_every_flawed_reply_has_a_passing_correction():
    for example in build_history(1500, seed=11):
        if example.flaws == ["no_signoff"] or not example.flaws:
            continue
        assert not review(example.report, example.sent).passed, example.flaws
        assert review(example.report, example.corrected).passed


def test_bad_habits_are_the_majority_where_the_story_needs_them():
    rng = random.Random(1)
    winter = next(
        r
        for r in (make_report(rng, i, "t") for i in range(5000))
        if r.issue == "no_heating" and r.month == "january"
    )
    angry = next(r for r in (make_report(rng, i, "t") for i in range(5000)) if r.tone == "angry")
    assert flaw_probabilities(winter)["wrong_tier"] > 0.5
    assert flaw_probabilities(angry)["compensation"] > 0.5


def test_flaw_rates_in_the_log_match_the_design():
    examples = build_history(4000, seed=5)
    angry = [e for e in examples if e.report.tone == "angry"]
    share = sum("compensation" in e.flaws for e in angry) / len(angry)
    assert 0.5 < share < 0.6
    gas = [e for e in examples if e.report.issue == "gas_smell"]
    assert all(SAFETY["gas"] in e.corrected for e in gas if e.corrected)
