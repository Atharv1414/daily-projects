"""Pricing models, all predicting the same three things per policy-year:

    frequency (claims per exposure-year), severity (cost per claim), pure premium (their product
    plus the large-loss loading).

Baselines first: a single book-average rate, and the insurer's current tariff rescaled to the
training experience. Then the two contenders: a frequency-severity GLM (Poisson and gamma with
log links, the industry standard) and gradient-boosted trees with Poisson and gamma losses.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import GammaRegressor, PoissonRegressor
from sklearn.metrics import mean_poisson_deviance
from sklearn.pipeline import Pipeline

from .config import Loadings, NotFittedError
from .features import NUMERIC_TREE, glm_transformer, tree_transformer


def implied_pure_premium(premium: pd.Series | np.ndarray, loadings: Loadings) -> np.ndarray:
    """Inverts the pricing formula: the claims cost a quoted premium allows for."""
    net = np.asarray(premium, dtype=float) / (1 + loadings.ipt_rate)
    return (
        net * (1 - loadings.commission_rate - loadings.profit_margin) - loadings.expense_per_policy
    )


def _frequency_target(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    exposure = df["exposure"].to_numpy(dtype=float)
    return df["claim_count"].to_numpy(dtype=float) / exposure, exposure


def _severity_rows(df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    claims = df[df["claim_count"] > 0]
    counts = claims["claim_count"].to_numpy(dtype=float)
    return claims, claims["incurred_capped"].to_numpy(dtype=float) / counts, counts


@dataclass
class PricingModel:
    """Shared interface and the large-loss loading every model adds on top."""

    name: str = "model"
    large_loss_loading: float = 0.0
    fitted: bool = field(default=False, init=False)

    def fit(self, train: pd.DataFrame, validation: pd.DataFrame | None = None) -> PricingModel:
        raise NotImplementedError

    def predict_frequency(self, df: pd.DataFrame) -> np.ndarray:
        raise NotImplementedError

    def predict_severity(self, df: pd.DataFrame) -> np.ndarray:
        raise NotImplementedError

    def predict_pure_premium(self, df: pd.DataFrame) -> np.ndarray:
        """Expected claims cost per exposure-year."""
        self._check()
        return self.predict_frequency(df) * self.predict_severity(df) + self.large_loss_loading

    def _check(self) -> None:
        if not self.fitted:
            raise NotFittedError(f"{self.name} has not been fitted")


@dataclass
class BookAverage(PricingModel):
    name: str = "book average"
    frequency_: float = 0.0
    severity_: float = 0.0

    def fit(self, train: pd.DataFrame, validation: pd.DataFrame | None = None) -> BookAverage:
        self.frequency_ = train["claim_count"].sum() / train["exposure"].sum()
        self.severity_ = train["incurred_capped"].sum() / max(train["claim_count"].sum(), 1)
        self.fitted = True
        return self

    def predict_frequency(self, df: pd.DataFrame) -> np.ndarray:
        self._check()
        return np.full(len(df), self.frequency_)

    def predict_severity(self, df: pd.DataFrame) -> np.ndarray:
        self._check()
        return np.full(len(df), self.severity_)


@dataclass
class CurrentTariff(PricingModel):
    """Today's prices turned back into pure premiums, then rescaled so they match the training
    years' total claims (otherwise the comparison would only measure the overall rate level).
    The tariff has no separate frequency: severity is held at the book average."""

    name: str = "current tariff"
    loadings: Loadings = field(default_factory=Loadings)
    scale_: float = 1.0
    severity_: float = 0.0

    def fit(self, train: pd.DataFrame, validation: pd.DataFrame | None = None) -> CurrentTariff:
        implied = np.clip(implied_pure_premium(train["current_premium"], self.loadings), 1.0, None)
        actual = train["incurred_capped"].sum() + self.large_loss_loading * train["exposure"].sum()
        self.scale_ = float(actual / (implied * train["exposure"]).sum())
        self.severity_ = train["incurred_capped"].sum() / max(train["claim_count"].sum(), 1)
        self.fitted = True
        return self

    def predict_pure_premium(self, df: pd.DataFrame) -> np.ndarray:
        self._check()
        implied = np.clip(implied_pure_premium(df["current_premium"], self.loadings), 1.0, None)
        return implied * self.scale_

    def predict_frequency(self, df: pd.DataFrame) -> np.ndarray:
        return (self.predict_pure_premium(df) - self.large_loss_loading) / self.severity_

    def predict_severity(self, df: pd.DataFrame) -> np.ndarray:
        self._check()
        return np.full(len(df), self.severity_)


@dataclass
class FrequencySeverityGLM(PricingModel):
    name: str = "GLM"
    alpha: float = 1e-4  # light ridge penalty: keeps sparse levels stable
    frequency_model: Pipeline | None = None
    severity_model: Pipeline | None = None

    def fit(
        self, train: pd.DataFrame, validation: pd.DataFrame | None = None
    ) -> FrequencySeverityGLM:
        y, w = _frequency_target(train)
        self.frequency_model = Pipeline(
            [
                ("features", glm_transformer()),
                ("poisson", PoissonRegressor(alpha=self.alpha, max_iter=1000)),
            ]
        ).fit(train, y, poisson__sample_weight=w)
        claims, sev, counts = _severity_rows(train)
        self.severity_model = Pipeline(
            [
                ("features", glm_transformer()),
                ("gamma", GammaRegressor(alpha=self.alpha * 10, max_iter=1000)),
            ]
        ).fit(claims, sev, gamma__sample_weight=counts)
        self.fitted = True
        return self

    def predict_frequency(self, df: pd.DataFrame) -> np.ndarray:
        self._check()
        assert self.frequency_model is not None
        return self.frequency_model.predict(df)

    def predict_severity(self, df: pd.DataFrame) -> np.ndarray:
        self._check()
        assert self.severity_model is not None
        return self.severity_model.predict(df)

    def relativities(self) -> pd.DataFrame:
        """Multiplicative frequency factor per one-hot level (vs the base level) and per standard
        deviation of each numeric factor: the table a pricing committee signs off."""
        self._check()
        assert self.frequency_model is not None
        names = self.frequency_model.named_steps["features"].get_feature_names_out()
        coefs = self.frequency_model.named_steps["poisson"].coef_
        return (
            pd.DataFrame({"factor": names, "coefficient": coefs, "relativity": np.exp(coefs)})
            .sort_values("relativity", ascending=False)
            .reset_index(drop=True)
        )


@dataclass
class FrequencySeverityGBM(PricingModel):
    """Histogram gradient boosting with Poisson and gamma losses. No-claims discount is forced to
    be monotone (more NCD never raises the price), a rule customers and the regulator expect.
    The number of trees is chosen on the validation year, never on the test year."""

    name: str = "GBM"
    seed: int = 7
    tree_options: tuple[int, ...] = (100, 250, 500)
    frequency_model: Pipeline | None = None
    severity_model: Pipeline | None = None
    chosen_trees_: int = 0
    tuning_: dict[int, float] = field(default_factory=dict)
    balance_: float = 1.0
    severity_balance_: float = 1.0

    def _booster(self, loss: str, trees: int) -> HistGradientBoostingRegressor:
        monotone = [-1 if name == "ncd_years" else 0 for name in NUMERIC_TREE] + [0, 0, 0]
        return HistGradientBoostingRegressor(
            loss=loss,
            learning_rate=0.05,
            max_iter=trees,
            max_leaf_nodes=15,
            min_samples_leaf=200,
            l2_regularization=1.0,
            monotonic_cst=monotone,
            early_stopping=False,
            random_state=self.seed,
        )

    def fit(
        self, train: pd.DataFrame, validation: pd.DataFrame | None = None
    ) -> FrequencySeverityGBM:
        y, w = _frequency_target(train)
        options = self.tree_options if validation is not None else self.tree_options[:1]
        best: tuple[float, int, Pipeline] | None = None
        for trees in options:
            model = Pipeline(
                [("features", tree_transformer()), ("gbm", self._booster("poisson", trees))]
            ).fit(train, y, gbm__sample_weight=w)
            if validation is None:
                best = (0.0, trees, model)
                break
            vy, vw = _frequency_target(validation)
            score = mean_poisson_deviance(vy, model.predict(validation), sample_weight=vw)
            self.tuning_[trees] = float(score)
            if best is None or score < best[0]:
                best = (score, trees, model)
        assert best is not None
        _, self.chosen_trees_, self.frequency_model = best
        # Balance property: total predicted claims equal total actual claims on training data,
        # which a Poisson GLM with an intercept has automatically and boosting does not.
        predicted = (self.frequency_model.predict(train) * w).sum()
        self.balance_ = float(train["claim_count"].sum() / predicted)

        claims, sev, counts = _severity_rows(train)
        self.severity_model = Pipeline(
            [
                ("features", tree_transformer()),
                ("gbm", self._booster("gamma", max(50, self.chosen_trees_ // 2))),
            ]
        ).fit(claims, sev, gbm__sample_weight=counts)
        # Same balance correction for cost per claim (a gamma GLM with a log link and an
        # intercept balances on its own; boosting does not).
        self.severity_balance_ = float(
            (sev * counts).sum() / (self.severity_model.predict(claims) * counts).sum()
        )
        self.fitted = True
        return self

    def predict_frequency(self, df: pd.DataFrame) -> np.ndarray:
        self._check()
        assert self.frequency_model is not None
        return self.frequency_model.predict(df) * self.balance_

    def predict_severity(self, df: pd.DataFrame) -> np.ndarray:
        self._check()
        assert self.severity_model is not None
        return self.severity_model.predict(df) * self.severity_balance_


def fit_all(
    train: pd.DataFrame,
    validation: pd.DataFrame,
    large_loss_loading: float,
    seed: int,
    loadings: Loadings,
) -> dict[str, PricingModel]:
    models: list[PricingModel] = [
        BookAverage(large_loss_loading=large_loss_loading),
        CurrentTariff(large_loss_loading=large_loss_loading, loadings=loadings),
        FrequencySeverityGLM(large_loss_loading=large_loss_loading),
        FrequencySeverityGBM(large_loss_loading=large_loss_loading, seed=seed),
    ]
    return {m.name: m.fit(train, validation) for m in models}
