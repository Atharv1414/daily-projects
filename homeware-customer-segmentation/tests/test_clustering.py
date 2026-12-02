import pandas as pd

from homeware_segmentation.clustering import cluster_customers, prepare_features
from homeware_segmentation.rfm import rfm_table, score_rfm


def scored_book(cleaned):
    sales, returns = cleaned
    return score_rfm(rfm_table(sales, returns, pd.Timestamp("2026-12-01")))


def test_features_are_standardised(cleaned):
    x = prepare_features(scored_book(cleaned))
    assert x.shape[1] == 3
    assert abs(x.mean(axis=0)).max() < 1e-9
    assert abs(x.std(axis=0) - 1).max() < 1e-9


def test_best_k_and_ordering(cleaned):
    scored = scored_book(cleaned)
    result = cluster_customers(scored, k_range=range(3, 5))
    assert result.k in (3, 4)
    assert set(result.silhouette_by_k) == {3, 4}
    assert result.profiles["avg_monetary"].is_monotonic_decreasing
    assert result.profiles["customers"].sum() == len(scored)
    assert -1 <= result.adjusted_rand_vs_rfm <= 1


def test_fixed_k_is_reproducible(cleaned):
    scored = scored_book(cleaned)
    a = cluster_customers(scored, k=4, k_range=range(3, 4))
    b = cluster_customers(scored, k=4, k_range=range(3, 4))
    assert a.k == 4
    assert a.labels.equals(b.labels)
