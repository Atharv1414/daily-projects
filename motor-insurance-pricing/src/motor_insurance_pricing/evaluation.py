"""How pricing models are judged, the way a pricing team would judge them.

* Poisson deviance on frequency: lower is better, the metric the frequency model optimises.
* Gini (ordered Lorenz curve): how well the model ranks policies from cheap to expensive
  by actual losses. Independent of the overall rate level.
* Actual / expected (A/E) overall and by predicted decile: is the model calibrated?
* Double lift: sort by the ratio of two models' prices; where they disagree, whose prices do
  actual losses follow?
* Cluster bootstrap by policyholder for intervals: renewals of one customer are not
  independent, so resampling policies would make intervals too narrow.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import mean_poisson_deviance


def poisson_deviance(df: pd.DataFrame, frequency: np.ndarray) -> float:
    exposure = df["exposure"].to_numpy(dtype=float)
    return float(
        mean_poisson_deviance(
            df["claim_count"].to_numpy(dtype=float) / exposure,
            np.clip(frequency, 1e-9, None),
            sample_weight=exposure,
        )
    )


def lorenz_curve(
    losses: np.ndarray, predicted: np.ndarray, exposure: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Cumulative share of exposure (x) and of losses (y), policies sorted by predicted pure
    premium from lowest to highest. Ties are broken by position so the curve is deterministic."""
    order = np.lexsort((np.arange(len(predicted)), predicted))
    x = np.concatenate([[0.0], np.cumsum(exposure[order]) / exposure.sum()])
    total = losses.sum()
    y = np.concatenate([[0.0], np.cumsum(losses[order]) / total]) if total > 0 else x.copy()
    return x, y


def gini(losses: np.ndarray, predicted: np.ndarray, exposure: np.ndarray) -> float:
    """1 - 2 x area under the ordered Lorenz curve. 0 = no better than random ordering;
    higher = cheap risks are really cheap and expensive ones really expensive."""
    x, y = lorenz_curve(
        np.asarray(losses, float), np.asarray(predicted, float), np.asarray(exposure, float)
    )
    return float(1.0 - 2.0 * np.trapezoid(y, x))


def actual_to_expected(df: pd.DataFrame, pure_premium: np.ndarray, loss_column: str) -> float:
    expected = (pure_premium * df["exposure"].to_numpy()).sum()
    return float(df[loss_column].sum() / expected)


def calibration_table(
    df: pd.DataFrame, pure_premium: np.ndarray, loss_column: str, bins: int = 10
) -> pd.DataFrame:
    """Predicted and actual loss cost per exposure-year in equal-exposure bands of prediction."""
    frame = pd.DataFrame(
        {
            "predicted": pure_premium,
            "exposure": df["exposure"].to_numpy(),
            "loss": df[loss_column].to_numpy(),
        }
    ).sort_values("predicted", kind="stable")
    frame["band"] = (
        np.minimum(
            (frame["exposure"].cumsum() / frame["exposure"].sum() * bins).astype(int), bins - 1
        )
        + 1
    )
    out = frame.groupby("band").apply(
        lambda g: pd.Series(
            {
                "exposure": g["exposure"].sum(),
                "predicted_cost": (g["predicted"] * g["exposure"]).sum() / g["exposure"].sum(),
                "actual_cost": g["loss"].sum() / g["exposure"].sum(),
            }
        ),
        include_groups=False,
    )
    out["actual_to_expected"] = out["actual_cost"] / out["predicted_cost"]
    return out.reset_index()


def double_lift(
    df: pd.DataFrame, model_a: np.ndarray, model_b: np.ndarray, loss_column: str, bins: int = 10
) -> pd.DataFrame:
    """Bands of the ratio a/b. Both models and the actuals are shown relative to their own
    average, so the chart shows ranking, not rate level."""
    exposure = df["exposure"].to_numpy()
    frame = pd.DataFrame(
        {
            "ratio": model_a / model_b,
            "a": model_a,
            "b": model_b,
            "exposure": exposure,
            "loss": df[loss_column].to_numpy(),
        }
    ).sort_values("ratio", kind="stable")
    frame["band"] = (
        np.minimum(
            (frame["exposure"].cumsum() / frame["exposure"].sum() * bins).astype(int), bins - 1
        )
        + 1
    )
    totals = {
        "a": (frame["a"] * frame["exposure"]).sum() / frame["exposure"].sum(),
        "b": (frame["b"] * frame["exposure"]).sum() / frame["exposure"].sum(),
        "loss": frame["loss"].sum() / frame["exposure"].sum(),
    }
    out = frame.groupby("band").apply(
        lambda g: pd.Series(
            {
                "model_a": (g["a"] * g["exposure"]).sum() / g["exposure"].sum() / totals["a"],
                "model_b": (g["b"] * g["exposure"]).sum() / g["exposure"].sum() / totals["b"],
                "actual": g["loss"].sum() / g["exposure"].sum() / totals["loss"],
            }
        ),
        include_groups=False,
    )
    return out.reset_index()


@dataclass(frozen=True)
class Interval:
    estimate: float
    low: float
    high: float

    def __str__(self) -> str:
        return f"{self.estimate:.4f} [{self.low:.4f}, {self.high:.4f}]"


def cluster_bootstrap(
    df: pd.DataFrame,
    statistic,  # (pd.DataFrame, np.ndarray row index) -> float
    samples: int,
    seed: int,
    cluster: str = "policyholder_id",
) -> Interval:
    """Percentile interval from resampling whole policyholders with replacement."""
    rng = np.random.default_rng(seed)
    codes, uniques = pd.factorize(df[cluster])
    members = pd.Series(np.arange(len(df))).groupby(codes).apply(np.asarray).to_list()
    estimate = statistic(df, np.arange(len(df)))
    values = []
    for _ in range(samples):
        picked = rng.integers(0, len(uniques), len(uniques))
        rows = np.concatenate([members[i] for i in picked])
        values.append(statistic(df, rows))
    low, high = np.percentile(values, [2.5, 97.5])
    return Interval(float(estimate), float(low), float(high))


def evaluate(
    df: pd.DataFrame, predictions: dict[str, dict[str, np.ndarray]], loss_column: str
) -> pd.DataFrame:
    """One row per model: deviance, Gini, A/E, and mean predicted cost."""
    rows = []
    losses = df[loss_column].to_numpy()
    exposure = df["exposure"].to_numpy()
    for name, p in predictions.items():
        rows.append(
            {
                "model": name,
                "poisson_deviance": poisson_deviance(df, p["frequency"]),
                "gini": gini(losses, p["pure_premium"], exposure),
                "actual_to_expected": actual_to_expected(df, p["pure_premium"], loss_column),
                "mean_pure_premium": float((p["pure_premium"] * exposure).sum() / exposure.sum()),
            }
        )
    return pd.DataFrame(rows)
