"""The end-to-end study: data -> cleaning -> split -> models -> evaluation -> pricing impact."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .cleaning import ModellingData, build_modelling_data
from .config import Settings
from .evaluation import (
    Interval,
    calibration_table,
    cluster_bootstrap,
    double_lift,
    evaluate,
    gini,
    poisson_deviance,
)
from .features import Split, add_rating_factors, random_split_leakage, temporal_split
from .generator import generate_book, true_log_frequency
from .models import FrequencySeverityGBM, FrequencySeverityGLM, PricingModel, fit_all
from .pricing import dislocation, mispricing_by_segment, technical_premium

log = logging.getLogger(__name__)
LOSS = "loss_cost"  # capped claims plus each policy's share of the large-loss loading


@dataclass
class StudyResult:
    settings: Settings
    data: ModellingData
    split: Split
    models: dict[str, PricingModel]
    validation_metrics: pd.DataFrame
    test_metrics: pd.DataFrame
    intervals: dict[str, Interval]
    calibration: dict[str, pd.DataFrame]
    double_lift_gbm_glm: pd.DataFrame
    double_lift_glm_tariff: pd.DataFrame
    mispricing: dict[str, pd.DataFrame]
    dislocation: pd.DataFrame
    leakage_share: float
    truth_correlation: dict[str, float]
    timings: dict[str, float]


def predict(models: dict[str, PricingModel], df: pd.DataFrame) -> dict[str, dict[str, np.ndarray]]:
    return {
        name: {"frequency": m.predict_frequency(df), "pure_premium": m.predict_pure_premium(df)}
        for name, m in models.items()
    }


def run_study(settings: Settings) -> StudyResult:
    timings: dict[str, float] = {}
    t0 = time.perf_counter()
    book = generate_book(settings)
    timings["generate"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    data = build_modelling_data(book.policies, book.claims, settings)
    frame = add_rating_factors(data.frame)
    frame[LOSS] = frame["incurred_capped"] + data.large_loss_loading * frame["exposure"]
    split = temporal_split(frame, settings)
    timings["clean_and_split"] = time.perf_counter() - t0
    log.info("split: %s", split.describe().to_dict("records"))

    t0 = time.perf_counter()
    models = fit_all(
        split.train, split.validation, data.large_loss_loading, settings.seed, settings.loadings
    )
    timings["fit"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    val_pred = predict(models, split.validation)
    test_pred = predict(models, split.test)
    validation_metrics = evaluate(split.validation, val_pred, LOSS)
    test_metrics = evaluate(split.test, test_pred, LOSS)

    test = split.test
    glm_pp = test_pred["GLM"]["pure_premium"]
    gbm_pp = test_pred["GBM"]["pure_premium"]
    tariff_pp = test_pred["current tariff"]["pure_premium"]
    glm_f = test_pred["GLM"]["frequency"]
    gbm_f = test_pred["GBM"]["frequency"]

    def gini_gain(df: pd.DataFrame, rows: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
        part = df.iloc[rows]
        loss, expo = part[LOSS].to_numpy(), part["exposure"].to_numpy()
        return gini(loss, a[rows], expo) - gini(loss, b[rows], expo)

    def deviance_gain(df: pd.DataFrame, rows: np.ndarray) -> float:
        part = df.iloc[rows]
        return poisson_deviance(part, glm_f[rows]) - poisson_deviance(part, gbm_f[rows])

    def single_gini(pp: np.ndarray):
        return lambda df, rows: gini(
            df.iloc[rows][LOSS].to_numpy(), pp[rows], df.iloc[rows]["exposure"].to_numpy()
        )

    n_boot = settings.bootstrap_samples
    intervals = {
        "gini GBM": cluster_bootstrap(test, single_gini(gbm_pp), n_boot, settings.seed),
        "gini GLM": cluster_bootstrap(test, single_gini(glm_pp), n_boot, settings.seed),
        "gini current tariff": cluster_bootstrap(
            test, single_gini(tariff_pp), n_boot, settings.seed
        ),
        "gini gain GBM - GLM": cluster_bootstrap(
            test, lambda df, r: gini_gain(df, r, gbm_pp, glm_pp), n_boot, settings.seed
        ),
        "gini gain GLM - current tariff": cluster_bootstrap(
            test, lambda df, r: gini_gain(df, r, glm_pp, tariff_pp), n_boot, settings.seed
        ),
        "deviance reduction GBM vs GLM": cluster_bootstrap(
            test, deviance_gain, n_boot, settings.seed
        ),
    }
    timings["evaluate"] = time.perf_counter() - t0

    # We know the true frequency, so we can also ask how close each model gets to it.
    true_log = true_log_frequency(test)
    truth = {
        name: float(np.corrcoef(true_log, np.log(np.clip(p["frequency"], 1e-9, None)))[0, 1])
        for name, p in test_pred.items()
        if name != "book average"
    }

    current_premium = test["current_premium"].to_numpy()
    proposed = technical_premium(glm_pp, settings.loadings)
    proposed = proposed * current_premium.sum() / proposed.sum()  # revenue-neutral rebase
    mispricing = {
        seg: mispricing_by_segment(test, tariff_pp, seg, LOSS)
        for seg in ("age_band", "region", "telematics", "vehicle_group_band")
    }
    young_powerful = test.assign(
        young_high_group=np.where(
            (test["driver_age"] < 25) & (test["vehicle_group"] >= 30),
            "under 25, group 30+",
            np.where(test["driver_age"] < 25, "under 25, group < 30", "25 and over"),
        )
    )
    interaction = (
        young_powerful.groupby("young_high_group")
        .apply(
            lambda g: pd.Series(
                {
                    "policies": len(g),
                    "actual_cost": g[LOSS].sum() / g["exposure"].sum(),
                    "GLM": (glm_pp[g.index] * g["exposure"]).sum() / g["exposure"].sum(),
                    "GBM": (gbm_pp[g.index] * g["exposure"]).sum() / g["exposure"].sum(),
                    "current tariff": (tariff_pp[g.index] * g["exposure"]).sum()
                    / g["exposure"].sum(),
                }
            ),
            include_groups=False,
        )
        .reset_index()
    )
    mispricing["young driver x vehicle group"] = interaction

    return StudyResult(
        settings=settings,
        data=data,
        split=split,
        models=models,
        validation_metrics=validation_metrics,
        test_metrics=test_metrics,
        intervals=intervals,
        calibration={
            name: calibration_table(test, p["pure_premium"], LOSS)
            for name, p in test_pred.items()
            if name != "book average"
        },
        double_lift_gbm_glm=double_lift(test, gbm_pp, glm_pp, LOSS),
        double_lift_glm_tariff=double_lift(test, glm_pp, tariff_pp, LOSS),
        mispricing=mispricing,
        dislocation=dislocation(current_premium, proposed),
        leakage_share=random_split_leakage(frame, settings.seed),
        truth_correlation=truth,
        timings=timings,
    )


def glm_relativities(result: StudyResult) -> pd.DataFrame:
    model = result.models["GLM"]
    assert isinstance(model, FrequencySeverityGLM)
    return model.relativities()


def gbm_tuning(result: StudyResult) -> dict[int, float]:
    model = result.models["GBM"]
    assert isinstance(model, FrequencySeverityGBM)
    return model.tuning_
