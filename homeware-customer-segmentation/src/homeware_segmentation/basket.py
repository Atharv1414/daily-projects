"""Market-basket analysis: Apriori frequent itemsets and significance-tested rules.

Association rules are notorious for surfacing coincidences, so every rule here
carries a one-sided hypergeometric p-value (is the pair bought together more
often than chance?) with a Benjamini-Hochberg correction across all rules
tested. Only rules that survive the correction are recommended.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations

import numpy as np
import pandas as pd
from scipy.stats import hypergeom


def baskets(sales: pd.DataFrame, item_col: str = "description") -> list[frozenset[str]]:
    """One set of distinct items per invoice."""
    return [frozenset(items) for items in sales.groupby("invoice_no")[item_col].agg(set)]


def apriori(transactions: list[frozenset[str]], min_support: float, max_len: int = 3) -> dict[frozenset, int]:
    """Frequent itemsets via the Apriori algorithm.

    Candidates of size k are built only from frequent itemsets of size k-1, and
    pruned if any (k-1)-subset is infrequent (the Apriori property).

    Returns:
        Mapping of itemset -> number of transactions containing it.
    """
    n = len(transactions)
    min_count = max(1, int(np.ceil(min_support * n)))
    counts = Counter(item for t in transactions for item in t)
    frequent: dict[frozenset, int] = {frozenset([i]): c for i, c in counts.items() if c >= min_count}
    current = set(frequent)
    size = 1
    while current and size < max_len:
        size += 1
        items = sorted({i for s in current for i in s})
        candidates = {
            frozenset(c)
            for s in current
            for i in items
            if i not in s and len(c := s | {i}) == size
            if all(frozenset(sub) in current for sub in combinations(c, size - 1))
        }
        if not candidates:
            break
        level: Counter = Counter()
        for t in transactions:
            if len(t) < size:
                continue
            for cand in candidates:
                if cand <= t:
                    level[cand] += 1
        current = {c for c, cnt in level.items() if cnt >= min_count}
        frequent.update({c: level[c] for c in current})
    return frequent


def benjamini_hochberg(p_values: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg adjusted p-values (false discovery rate control)."""
    p = np.asarray(p_values, dtype=float)
    m = len(p)
    if m == 0:
        return p
    order = np.argsort(p)
    ranked = p[order] * m / np.arange(1, m + 1)
    adjusted = np.minimum.accumulate(ranked[::-1])[::-1].clip(max=1.0)
    out = np.empty(m)
    out[order] = adjusted
    return out


def association_rules(
    transactions: list[frozenset[str]],
    min_support: float = 0.005,
    min_confidence: float = 0.05,
    max_len: int = 3,
    alpha: float = 0.05,
) -> pd.DataFrame:
    """Rules ``antecedent -> consequent`` (single-item consequent) with lift and significance.

    Columns: antecedent, consequent, support, confidence, lift, leverage,
    conviction, count, improvement, improvement_p, p_value, q_value
    (BH-adjusted), significant and actionable.

    ``improvement`` is the rule's confidence minus the best confidence of any
    simpler rule with the same consequent (Bayardo's minimum-improvement idea).
    A rule such as ``{fitted sheet, cushion pad} -> cushion cover`` can be
    significant only because ``cushion pad -> cushion cover`` is. So a
    multi-item rule is *actionable* only if, among baskets that already contain
    the best simpler antecedent, the extra items still raise the consequent's
    rate significantly (one-sided hypergeometric test, ``improvement_p``).
    """
    n = len(transactions)
    itemsets = apriori(transactions, min_support, max_len)
    rows = []
    for itemset, count in itemsets.items():
        if len(itemset) < 2:
            continue
        for consequent in itemset:
            antecedent = itemset - {consequent}
            n_a = itemsets[antecedent]
            n_c = itemsets[frozenset([consequent])]
            confidence = count / n_a
            if confidence < min_confidence:
                continue
            support_c = n_c / n
            lift = confidence / support_c
            leverage = count / n - (n_a / n) * support_c
            conviction = np.inf if confidence >= 1 else (1 - support_c) / (1 - confidence)
            # P(X >= count) when n_a baskets are drawn at random from n, of which n_c contain the consequent.
            p_value = float(hypergeom.sf(count - 1, n, n_c, n_a))
            simpler = [
                (itemsets[sub | {consequent}] / itemsets[sub], sub)
                for size in range(1, len(antecedent))
                for sub in map(frozenset, combinations(sorted(antecedent), size))
            ]
            if simpler:
                best_conf, best_sub = max(simpler, key=lambda pair: pair[0])
                improvement = confidence - best_conf
                n_s, n_sc = itemsets[best_sub], itemsets[best_sub | {consequent}]
                improvement_p = float(hypergeom.sf(count - 1, n_s, n_sc, n_a))
            else:
                improvement, improvement_p = confidence - support_c, p_value
            rows.append(
                {
                    "antecedent": " + ".join(sorted(antecedent)),
                    "consequent": consequent,
                    "antecedent_size": len(antecedent),
                    "count": count,
                    "support": count / n,
                    "confidence": confidence,
                    "lift": lift,
                    "leverage": leverage,
                    "conviction": conviction,
                    "improvement": improvement,
                    "improvement_p": improvement_p,
                    "p_value": p_value,
                }
            )
    columns = [
        "antecedent",
        "consequent",
        "antecedent_size",
        "count",
        "support",
        "confidence",
        "lift",
        "leverage",
        "conviction",
        "improvement",
        "improvement_p",
        "p_value",
        "q_value",
        "significant",
        "actionable",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)
    rules = pd.DataFrame(rows)
    rules["q_value"] = benjamini_hochberg(rules["p_value"].to_numpy())
    rules["significant"] = (rules["q_value"] < alpha) & (rules["lift"] > 1)
    # The improvement tests are a second family of tests, so they get their own BH correction.
    multi = rules["antecedent_size"] > 1
    improvement_q = rules["p_value"].copy()
    improvement_q[multi] = benjamini_hochberg(rules.loc[multi, "improvement_p"].to_numpy())
    rules["actionable"] = rules["significant"] & (rules["improvement"] > 0) & (improvement_q < alpha)
    rules = rules.sort_values(["actionable", "significant", "lift", "count"], ascending=False)
    return rules[columns].reset_index(drop=True)


def recommend(rules: pd.DataFrame, basket: set[str], top_n: int = 3) -> list[str]:
    """Next-best products for a basket from actionable rules whose antecedent it contains."""
    if rules.empty:
        return []
    candidates: dict[str, float] = {}
    for row in rules[rules["actionable"]].itertuples():
        antecedent = set(row.antecedent.split(" + "))
        if antecedent <= basket and row.consequent not in basket:
            candidates[row.consequent] = max(candidates.get(row.consequent, 0.0), row.confidence)
    return [item for item, _ in sorted(candidates.items(), key=lambda kv: (-kv[1], kv[0]))[:top_n]]
