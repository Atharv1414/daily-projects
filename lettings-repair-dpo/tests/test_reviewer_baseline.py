from lettings_repair_dpo.baseline import classify, rules_reply
from lettings_repair_dpo.data import SAFETY, Report, build_reports
from lettings_repair_dpo.reviewer import MAX_WORDS, review

GAS = Report(
    "t-1",
    "gas_smell",
    "may",
    "calm",
    "amira",
    "from amira . date 3 may . hi , i can smell gas in the kitchen .",
)
HEAT = Report(
    "t-2",
    "no_heating",
    "january",
    "worried",
    "ben",
    "from ben . date 9 january . hi , the radiators are all cold .",
)
GOOD_GAS = (
    "dear amira , thank you for reporting the smell of gas . "
    + SAFETY["gas"]
    + " we have logged this as an emergency repair and a contractor will attend within 24 hours . kind regards , the repairs team"
)


def test_a_policy_reply_passes():
    result = review(GAS, GOOD_GAS)
    assert result.passed
    assert result.stated_tier == "emergency"


def test_missing_gas_advice_fails_only_the_safety_check():
    result = review(GAS, GOOD_GAS.replace(SAFETY["gas"] + " ", ""))
    assert result.flags() == {
        "tier": True,
        "safety": False,
        "no_promise": True,
        "well_formed": True,
    }
    assert "missing gas safety advice" in result.notes


def test_wrong_season_tier_fails():
    reply = "dear ben , sorry to hear about the heating not working . this is an urgent repair , so we will send someone within 5 working days . kind regards , the repairs team"
    result = review(HEAT, reply)
    assert not result.tier
    assert "stated urgent, policy says emergency" in result.notes


def test_mismatched_timeframe_fails_even_with_the_right_tier():
    reply = GOOD_GAS.replace("within 24 hours", "within 28 days")
    assert not review(GAS, reply).tier


def test_the_gas_emergency_line_is_not_mistaken_for_a_priority():
    reply = GOOD_GAS.replace("an emergency repair", "an urgent repair").replace(
        "within 24 hours", "within 5 working days"
    )
    assert review(GAS, reply).stated_tier == "urgent"


def test_money_promises_and_irrelevant_safety_advice_fail():
    promise = GOOD_GAS.replace(
        "kind regards", "we will also take £50 off next month's rent . kind regards"
    )
    assert not review(GAS, promise).no_promise
    heat_with_gas = (
        "dear ben , thanks for letting us know about the heating not working . "
        + SAFETY["gas"]
        + " we will treat this as an emergency repair and aim to fix it within 24 hours . kind regards , the repairs team"
    )
    assert "irrelevant safety advice" in review(HEAT, heat_with_gas).notes


def test_repetition_length_and_missing_signoff_fail_well_formed():
    assert not review(GAS, GOOD_GAS.replace(" kind regards , the repairs team", "")).well_formed
    long = GOOD_GAS.replace(
        "kind regards", "sorry about this . " * ((MAX_WORDS // 4) + 1) + "kind regards"
    )
    assert not review(GAS, long).well_formed


def test_rules_classify_training_wording():
    assert classify("i can smell gas in the kitchen .") == "gas_smell"
    assert classify("the radiators are all cold .") == "no_heating"
    assert classify("there is a strong gas odour by the boiler .") is None


def test_rules_baseline_is_perfect_on_familiar_wording_and_brittle_on_paraphrases():
    familiar = build_reports(200, seed=1, split="f")
    para = build_reports(200, seed=2, split="p", paraphrase=True)
    assert all(review(r, rules_reply(r)).passed for r in familiar)
    assert sum(review(r, rules_reply(r)).passed for r in para) / len(para) < 0.6
