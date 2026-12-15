"""The whole study, in the order that keeps it honest.

Train: fit every candidate. Validation: pick one model, and give the churn-risk baseline its best
cut-off. Then refit both on train plus validation, and open the test set once.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeRegressor, export_text

from retention_uplift import evaluation as ev
from retention_uplift.cleaning import (
    OUTCOME,
    TREATMENT,
    CleaningLog,
    DataError,
    ExperimentCheck,
    check_experiment,
    clean,
    features,
    split,
)
from retention_uplift.config import Economics, Settings
from retention_uplift.generator import generate_agent_log, generate_pilot
from retention_uplift.learners import ChurnRisk, TLearner, UpliftModel, candidate_models
from retention_uplift.observational import adjusted_effect, naive_difference
from retention_uplift.policy import (
    Policy,
    customer_value,
    expected_gain,
    policy_profit_terms,
    realised_profit,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Group:
    """One part of the data, unpacked."""

    table: pd.DataFrame
    x: pd.DataFrame
    t: np.ndarray
    y: np.ndarray
    price: np.ndarray

    @classmethod
    def of(cls, table: pd.DataFrame) -> Group:
        return cls(
            table,
            features(table),
            table[TREATMENT].to_numpy(),
            table[OUTCOME].to_numpy(),
            table["monthly_price"].to_numpy(),
        )


@dataclass
class Study:
    settings: Settings
    cleaning: CleaningLog
    experiment: ExperimentCheck
    average_effect: ev.Interval
    selection: pd.DataFrame
    chosen: str
    comparison: pd.DataFrame
    policies: pd.DataFrame
    bands: pd.DataFrame
    calibration: float
    rules: str
    rules_agreement: float
    learning: pd.DataFrame
    observational: pd.DataFrame
    test: Group
    scores: dict[str, np.ndarray]
    gain: np.ndarray
    profit_by_share: pd.DataFrame
    model: UpliftModel
    truth_check: dict[str, dict[str, float]]


def reference_profit(
    fit_on: Group, to: Group, economics: Economics, seed: int
) -> tuple[np.ndarray, np.ndarray]:
    """Predicted profit without and with the offer, used only to take noise out of estimates."""
    model = TLearner(seed).fit(fit_on.x, fit_on.t, fit_on.y)
    without = model.stay_without(to.x)
    with_offer = np.clip(without + model.uplift(to.x), 0, 1)
    value = customer_value(to.price, economics)
    return (
        without * value,
        with_offer * (value - economics.discount_total) - economics.contact_cost,
    )


def best_share(score: np.ndarray, group: Group, terms: np.ndarray) -> float:
    """Share of the base to target, by estimated profit, in steps of one percent."""
    running = np.cumsum(terms[np.argsort(-score, kind="stable")])
    shares = np.arange(0, 101) / 100
    cuts = np.round(shares * len(score)).astype(int)
    totals = np.concatenate([[0.0], running])[cuts]
    return float(shares[int(np.argmax(totals))])


def top_share(score: np.ndarray, share: float) -> np.ndarray:
    chosen = np.zeros(len(score), dtype=bool)
    chosen[np.argsort(-score, kind="stable")[: round(share * len(score))]] = True
    return chosen


def true_gain(truth: pd.DataFrame, group: Group, economics: Economics) -> np.ndarray:
    t = truth.set_index("customer_id").loc[group.table["customer_id"]]
    without = t["stay_without"].to_numpy()
    return expected_gain(without, t["stay_with"].to_numpy() - without, group.price, economics)


def learning_curve(
    pool: Group, test: Group, truth: pd.DataFrame, settings: Settings, name: str
) -> pd.DataFrame:
    """How big did the pilot have to be? Uses the synthetic truth, so the curve is free of test
    noise: what moves is only the quality of the model."""
    economics = settings.economics
    gain = true_gain(truth, test, economics)
    rng = np.random.default_rng(settings.seed + 5)
    rows = []
    for size in (2_500, 5_000, 10_000, 20_000, len(pool.y)):
        if size > len(pool.y):
            continue
        for repeat in range(1 if size == len(pool.y) else 5):
            rows_in = rng.choice(len(pool.y), size, replace=False)
            model = next(m for m in candidate_models(settings.folds, repeat) if m.name == name)
            model.fit(pool.x.iloc[rows_in], pool.t[rows_in], pool.y[rows_in])
            offer = (
                expected_gain(
                    model.stay_without(test.x), model.uplift(test.x), test.price, economics
                )
                > 0
            )
            rows.append(
                {
                    "pilot_customers": size,
                    "repeat": repeat,
                    "profit_per_1000": float(np.where(offer, gain, 0).mean() * 1000),
                }
            )
    return pd.DataFrame(rows)


def observational_table(settings: Settings, pilot_effect: ev.Interval) -> pd.DataFrame:
    log = generate_agent_log(settings.customers, settings.seed + 1)
    table, _ = clean(log.raw)
    group = Group.of(table)
    truth = float((log.truth["stay_with"] - log.truth["stay_without"]).mean())
    rows = [
        ("Agent log, simple comparison", naive_difference(group.t, group.y)),
        (
            "Agent log, adjusted",
            adjusted_effect(group.x, group.t, group.y, settings.folds, settings.seed),
        ),
        ("Randomised pilot", pilot_effect),
    ]
    frame = pd.DataFrame(
        [{"source": name, **{k: v * 100 for k, v in asdict(i).items()}} for name, i in rows]
    )
    frame["true_effect"] = truth * 100
    return frame


def run(settings: Settings) -> Study:
    economics = settings.economics
    pilot = generate_pilot(settings.customers, settings.seed)
    table, log = clean(pilot.raw)
    experiment = check_experiment(table)
    if not experiment.ok:
        raise DataError(f"the pilot split is not random: {experiment}")
    logger.info("cleaned %s customers, split p=%.3f", len(table), experiment.split_p_value)
    average = naive_difference(table[TREATMENT].to_numpy(), table[OUTCOME].to_numpy())

    parts = {
        k: Group.of(v)
        for k, v in split(
            table, settings.validation_share, settings.test_share, settings.seed
        ).items()
    }
    train, validation, test = parts["train"], parts["validation"], parts["test"]

    # Choosing: validation only.
    rows = []
    for model in candidate_models(settings.folds, settings.seed):
        score = model.fit(train.x, train.t, train.y).uplift(validation.x)
        curve = ev.qini_curve(score, validation.t, validation.y)
        rows.append({"model": model.name, "validation_qini": curve.coefficient})
        logger.info("%s: validation qini %.2f", model.name, curve.coefficient)
    selection = pd.DataFrame(rows).sort_values("validation_qini", ascending=False)
    chosen = str(selection.iloc[0]["model"])

    everyone = np.ones(len(validation.y), dtype=bool)
    without, with_offer = reference_profit(train, validation, economics, settings.seed + 2)
    terms = policy_profit_terms(
        everyone,
        validation.t,
        realised_profit(validation.y, validation.t, validation.price, economics),
        without,
        with_offer,
    )
    risk = ChurnRisk(settings.seed).fit(train.x, train.t, train.y)
    risk_share = best_share(risk.uplift(validation.x), validation, terms)

    # Refit on everything except the test set, then open it.
    pool = Group.of(pd.concat([train.table, validation.table], ignore_index=True))
    models: dict[str, UpliftModel] = {
        m.name: m.fit(pool.x, pool.t, pool.y)
        for m in [ChurnRisk(settings.seed), *candidate_models(settings.folds, settings.seed)]
    }
    scores = {name: m.uplift(test.x) for name, m in models.items()}
    comparison = ev.bootstrap_qini(
        scores, test.t, test.y, settings.bootstrap_rounds, settings.seed, against="churn_risk"
    )

    best = models[chosen]
    gain = expected_gain(best.stay_without(test.x), scores[chosen], test.price, economics)
    profit = realised_profit(test.y, test.t, test.price, economics)
    without, with_offer = reference_profit(pool, test, economics, settings.seed + 2)
    truth_gain = true_gain(pilot.truth, test, economics)
    effect = policy_profit_terms(
        np.ones(len(test.y), dtype=bool), test.t, profit, without, with_offer
    )
    candidates = [
        Policy("Offer to everyone", np.ones(len(test.y))),
        Policy(
            f"Highest churn risk, top {risk_share:.0%}",
            top_share(scores["churn_risk"], risk_share).astype(float),
        ),
        Policy(f"Uplift ({chosen})", gain),
    ]
    reference = np.where(candidates[1].offer, effect, 0.0)
    policy_rows = []
    for policy in candidates:
        value = np.where(policy.offer, effect, 0.0)
        estimate = ev.mean_interval(value, 1000)
        versus = ev.mean_interval(value - reference, 1000)
        policy_rows.append(
            {
                "policy": policy.name,
                "share_offered": policy.share,
                "profit_per_1000": estimate.estimate,
                "low": estimate.low,
                "high": estimate.high,
                "gain_over_risk": versus.estimate,
                "gain_low": versus.low,
                "gain_high": versus.high,
                "true_profit_per_1000": float(np.where(policy.offer, truth_gain, 0).mean() * 1000),
            }
        )
    policy_rows.append(
        {
            "policy": "Perfect knowledge (not achievable)",
            "share_offered": float((truth_gain > 0).mean()),
            "true_profit_per_1000": float(np.maximum(truth_gain, 0).mean() * 1000),
        }
    )

    shares = np.arange(0, 101) / 100
    by_share = pd.DataFrame({"share": shares})
    for label, score in (("churn_risk", scores["churn_risk"]), ("uplift", gain)):
        running = np.concatenate([[0.0], np.cumsum(effect[np.argsort(-score, kind="stable")])])
        cuts = np.round(shares * len(score)).astype(int)
        by_share[label] = running[cuts] / len(score) * 1000

    surrogate = DecisionTreeRegressor(max_depth=3, min_samples_leaf=500, random_state=0)
    filled = pool.x.fillna(pool.x.median())
    pool_gain = expected_gain(best.stay_without(pool.x), best.uplift(pool.x), pool.price, economics)
    surrogate.fit(filled, pool_gain)
    by_rule = surrogate.predict(test.x.fillna(pool.x.median())) > 0

    true_uplift = (
        pilot.truth.assign(u=pilot.truth["stay_with"] - pilot.truth["stay_without"])
        .set_index("customer_id")["u"]
        .loc[test.table["customer_id"]]
        .to_numpy()
    )
    return Study(
        settings=settings,
        cleaning=log,
        experiment=experiment,
        average_effect=average,
        selection=selection,
        chosen=chosen,
        comparison=comparison,
        policies=pd.DataFrame(policy_rows),
        bands=ev.uplift_by_band(scores[chosen], test.t, test.y),
        calibration=ev.calibration_slope(scores[chosen], test.t, test.y),
        rules=export_text(surrogate, feature_names=list(filled.columns), decimals=1),
        rules_agreement=float((by_rule == (gain > 0)).mean()),
        learning=learning_curve(pool, test, pilot.truth, settings, chosen),
        observational=observational_table(settings, average),
        test=test,
        scores=scores,
        gain=gain,
        profit_by_share=by_share,
        model=best,
        truth_check={
            name: ev.against_truth(score, true_uplift)
            for name, score in scores.items()
            if name != "churn_risk"
        },
    )


def call_list(study: Study, limit: int | None = None) -> pd.DataFrame:
    """Customers worth an offer, best first, with the figures an agent or manager would ask for."""
    test = study.test
    frame = pd.DataFrame(
        {
            "customer_id": test.table["customer_id"],
            "expected_gain_gbp": study.gain.round(2),
            "chance_of_leaving": (1 - study.model.stay_without(test.x)).round(3),
            "offer_effect_points": (study.scores[study.chosen] * 100).round(1),
            "price_rise_pct": test.table["price_rise_pct"],
            "rival_fibre": test.table["rival_fibre"],
            "faults_90d": test.table["faults_90d"],
            "days_to_contract_end": test.table["days_to_contract_end"],
        }
    )
    frame = frame[frame["expected_gain_gbp"] > 0].sort_values(
        ["expected_gain_gbp", "customer_id"], ascending=[False, True], ignore_index=True
    )
    return frame if limit is None else frame.head(limit)
