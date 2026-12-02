"""K-means clustering on RFM features, compared with the rule-based segments.

Rule-based RFM is easy to explain; k-means finds the groups the data actually
contains. Running both and measuring how much they agree (adjusted Rand index)
tells the marketing team whether the simple rules are leaving structure on the
table.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

FEATURES = ["recency_days", "frequency", "monetary"]


@dataclass
class ClusterResult:
    """Outcome of the k-means search."""

    k: int
    silhouette_by_k: dict[int, float]
    labels: pd.Series
    profiles: pd.DataFrame
    adjusted_rand_vs_rfm: float


def prepare_features(table: pd.DataFrame) -> np.ndarray:
    """Log-transform (RFM is heavily right-skewed) and standardise the features."""
    logged = np.log1p(table[FEATURES].to_numpy(dtype=float))
    return StandardScaler().fit_transform(logged)


def choose_k(x: np.ndarray, k_range: range = range(2, 8), seed: int = 0) -> dict[int, float]:
    """Silhouette score for each candidate k (computed on up to 3,000 points)."""
    scores: dict[int, float] = {}
    sample = min(3000, len(x))
    for k in k_range:
        labels = KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(x)
        scores[k] = float(silhouette_score(x, labels, sample_size=sample, random_state=seed))
    return scores


def cluster_customers(
    scored: pd.DataFrame, k: int | None = None, k_range: range = range(3, 7), seed: int = 0
) -> ClusterResult:
    """Cluster customers on RFM and describe each cluster.

    Args:
        scored: Output of :func:`homeware_segmentation.rfm.score_rfm`.
        k: Fixed number of clusters; if ``None`` the best silhouette in ``k_range`` wins.
        k_range: Candidate cluster counts. Starts at 3 because k=2 nearly always
            wins on silhouette but only says "active vs lapsed".
        seed: Random seed for reproducibility.
    """
    x = prepare_features(scored)
    silhouettes = choose_k(x, k_range, seed)
    best_k = k if k is not None else max(silhouettes, key=lambda kk: silhouettes[kk])
    model = KMeans(n_clusters=best_k, n_init=10, random_state=seed).fit(x)

    raw = pd.Series(model.labels_, index=scored.index)
    # Relabel clusters by average monetary value (cluster 1 = highest value) so names are stable.
    order = scored.groupby(raw)["monetary"].mean().sort_values(ascending=False).index
    relabel = {old: new for new, old in enumerate(order, start=1)}
    labels = raw.map(relabel).rename("cluster")

    profiles = scored.groupby(labels).agg(
        customers=("monetary", "size"),
        avg_recency_days=("recency_days", "mean"),
        avg_frequency=("frequency", "mean"),
        avg_monetary=("monetary", "mean"),
        revenue=("monetary", "sum"),
    )
    profiles["revenue_share"] = profiles["revenue"] / profiles["revenue"].sum()
    profiles["top_rfm_segment"] = scored.groupby(labels)["segment"].agg(lambda s: s.value_counts().idxmax())
    ari = float(adjusted_rand_score(scored["segment"], labels))
    return ClusterResult(best_k, silhouettes, labels, profiles.round(2), ari)
