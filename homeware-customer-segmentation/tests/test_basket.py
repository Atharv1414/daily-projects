from itertools import combinations

import numpy as np
import pytest
from scipy.stats import hypergeom

from homeware_segmentation.basket import apriori, association_rules, baskets, benjamini_hochberg, recommend

T = [frozenset(t) for t in ["AB", "AB", "ABC", "AC", "BC", "D", "AB", "C"]]


def brute_force(transactions, min_count, max_len):
    items = sorted({i for t in transactions for i in t})
    out = {}
    for size in range(1, max_len + 1):
        for combo in combinations(items, size):
            s = frozenset(combo)
            count = sum(s <= t for t in transactions)
            if count >= min_count:
                out[s] = count
    return out


def test_apriori_matches_brute_force():
    assert apriori(T, min_support=0.25, max_len=3) == brute_force(T, 2, 3)


def test_apriori_on_generated_baskets(cleaned):
    tx = baskets(cleaned[0])
    assert apriori(tx, 0.02, 2) == brute_force(tx, int(np.ceil(0.02 * len(tx))), 2)


def test_benjamini_hochberg_known_values():
    adj = benjamini_hochberg(np.array([0.01, 0.04, 0.03, 0.20]))
    assert adj == pytest.approx([0.04, 0.0533333, 0.0533333, 0.20], rel=1e-4)
    assert benjamini_hochberg(np.array([])).size == 0


def test_rule_metrics_hand_calculated():
    rules = association_rules(T, min_support=0.25, min_confidence=0.0, max_len=2)
    r = rules[(rules["antecedent"] == "A") & (rules["consequent"] == "B")].iloc[0]
    # A in 5 baskets, B in 5, A&B in 4, n = 8
    assert r["support"] == pytest.approx(4 / 8)
    assert r["confidence"] == pytest.approx(4 / 5)
    assert r["lift"] == pytest.approx((4 / 5) / (5 / 8))
    assert r["leverage"] == pytest.approx(4 / 8 - (5 / 8) * (5 / 8))
    assert r["conviction"] == pytest.approx((1 - 5 / 8) / (1 - 4 / 5))
    assert r["p_value"] == pytest.approx(hypergeom.sf(3, 8, 5, 5))


def test_planted_affinities_are_found_and_noise_is_not(cleaned):
    rules = association_rules(baskets(cleaned[0]), min_support=0.005)
    actionable = rules[rules["actionable"]]
    pairs = set(zip(actionable["antecedent"], actionable["consequent"], strict=True))
    assert ("Glass Cafetiere 8 Cup", "Stoneware Mug") in pairs
    assert ("Ceramic Table Lamp", "LED Filament Bulb") in pairs
    # No product is planted with the jute rug, so it should never be a significant antecedent.
    assert not rules[rules["significant"] & (rules["antecedent"] == "Jute Rug 120x170")].shape[0]


def test_multi_item_rules_must_beat_simpler_rules(cleaned):
    rules = association_rules(baskets(cleaned[0]), min_support=0.005)
    multi = rules[rules["actionable"] & (rules["antecedent_size"] > 1)]
    assert (multi["improvement"] > 0).all()


def test_no_rules_when_support_too_high():
    rules = association_rules(T, min_support=0.9)
    assert rules.empty and "lift" in rules.columns
    assert recommend(rules, {"A"}) == []


def test_recommend_from_rules(cleaned):
    rules = association_rules(baskets(cleaned[0]), min_support=0.005)
    recs = recommend(rules, {"Linen Duvet Cover Double"})
    assert recs[0] == "Linen Pillowcase Pair"
    assert "Linen Duvet Cover Double" not in recs
