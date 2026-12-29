"""The experiments, each returning plain data so the CLI and the tests share one path."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .active import LabellingRun, labels_to_reach, run_labelling_experiment
from .config import Settings
from .conformal import (
    control_miss_rate,
    control_miss_rate_by_group,
    measure_miss_rate,
    naive_threshold,
)
from .costs import PolicyCost, cheapest_threshold, cost_of_policy
from .data import FEATURE_COLUMNS, generate_welds
from .drift import compare_periods
from .evaluation import (
    bootstrap_interval,
    calibration_report,
    lift_at_budget,
    paired_bootstrap_difference,
    score_pair,
)
from .features import FeatureBuilder, FeatureMatrix
from .models import GradientBoosted, HeatInputRule, PenalisedLogistic, Scorer
from .splits import Split, random_split_for_comparison, temporal_split


@dataclass
class Prepared:
    """A dataset, its splits and its design matrix: the starting point of every experiment."""

    frame: pd.DataFrame
    split: Split
    matrix: FeatureMatrix
    labels: np.ndarray
    builder: FeatureBuilder

    def rows(self, which: str) -> np.ndarray:
        return getattr(self.split, which)


def prepare(settings: Settings, seed: int | None = None) -> Prepared:
    data_settings = (
        settings.data
        if seed is None
        else type(settings.data)(
            **{
                **settings.data.__dict__,
                "seed": seed,
            }
        )
    )
    frame = generate_welds(data_settings)
    split = temporal_split(frame, settings.splits)
    builder = FeatureBuilder().fit(frame.iloc[split.train])
    matrix = builder.transform(frame)
    labels = frame["is_defective"].to_numpy().astype(int)
    return Prepared(frame=frame, split=split, matrix=matrix, labels=labels, builder=builder)


def _fit(model: Scorer, prepared: Prepared, rows: np.ndarray) -> Scorer:
    return model.fit(prepared.matrix.values[rows], prepared.labels[rows])


def compare_models(prepared: Prepared, settings: Settings) -> dict[str, Any]:
    """The working model against a linear model and against the rule the shop uses today."""
    train = prepared.split.train
    test = prepared.split.test

    models: dict[str, Scorer] = {
        "heat input rule": HeatInputRule(columns=prepared.matrix.columns),
        "logistic regression": PenalisedLogistic(),
        "gradient boosting": GradientBoosted(),
    }
    results: dict[str, Any] = {"models": {}}
    scores: dict[str, np.ndarray] = {}
    for name, model in models.items():
        _fit(model, prepared, train)
        score = model.predict_proba(prepared.matrix.values[test])
        scores[name] = score
        average_precision, roc_auc = score_pair(prepared.labels[test], score)
        point, low, high = bootstrap_interval(prepared.labels[test], score, seed=1)
        results["models"][name] = {
            "average_precision": average_precision,
            "average_precision_low": low,
            "average_precision_high": high,
            "roc_auc": roc_auc,
            "defects_caught_at_10pct": lift_at_budget(prepared.labels[test], score, 0.10),
            "defects_caught_at_25pct": lift_at_budget(prepared.labels[test], score, 0.25),
        }
        del point

    difference, low, high = paired_bootstrap_difference(
        prepared.labels[test], scores["gradient boosting"], scores["heat input rule"], seed=2
    )
    results["gradient_boosting_minus_rule"] = {
        "average_precision_difference": difference,
        "ci_low": low,
        "ci_high": high,
    }

    calibration = calibration_report(prepared.labels[test], scores["gradient boosting"])
    results["calibration"] = {
        "brier": calibration.brier,
        "expected_calibration_error": calibration.expected_calibration_error,
        "bins": calibration.bins,
    }
    results["defect_rate_test"] = float(prepared.labels[test].mean())
    results["scores"] = scores
    del settings
    return results


def leakage_demonstration(prepared: Prepared, settings: Settings) -> dict[str, float]:
    """The same model, judged two ways: split by batch and time, or split at random.

    Average precision cannot be compared across the two directly, because the test sets have
    different defect rates and average precision starts at the base rate. Both are therefore
    divided by their own base rate, giving the lift over inspecting at random, which is the thing
    the shop would actually experience.
    """
    honest = GradientBoosted().fit(
        prepared.matrix.values[prepared.split.train], prepared.labels[prepared.split.train]
    )
    honest_score = score_pair(
        prepared.labels[prepared.split.test],
        honest.predict_proba(prepared.matrix.values[prepared.split.test]),
    )

    naive_split = random_split_for_comparison(prepared.frame, seed=3)
    naive = GradientBoosted().fit(
        prepared.matrix.values[naive_split.train], prepared.labels[naive_split.train]
    )
    naive_score = score_pair(
        prepared.labels[naive_split.test],
        naive.predict_proba(prepared.matrix.values[naive_split.test]),
    )
    del settings
    honest_base = float(prepared.labels[prepared.split.test].mean())
    naive_base = float(prepared.labels[naive_split.test].mean())
    return {
        "grouped_temporal_average_precision": honest_score[0],
        "grouped_temporal_base_rate": honest_base,
        "grouped_temporal_lift": honest_score[0] / honest_base,
        "grouped_temporal_roc_auc": honest_score[1],
        "random_split_average_precision": naive_score[0],
        "random_split_base_rate": naive_base,
        "random_split_lift": naive_score[0] / naive_base,
        "random_split_roc_auc": naive_score[1],
        "lift_inflation": naive_score[0] / naive_base - honest_score[0] / honest_base,
    }


def labelling_experiment(prepared: Prepared, settings: Settings) -> dict[str, Any]:
    """Run every query strategy over the same budget and seeds."""
    pool = prepared.split.train
    test = prepared.split.test
    runs: list[LabellingRun] = []
    for strategy in (
        "random",
        "uncertainty",
        "positive",
        "committee",
        "diversity",
        "uncertainty+diversity",
    ):
        for seed in settings.active.seeds:
            runs.append(
                run_labelling_experiment(
                    strategy,
                    prepared.matrix.values,
                    prepared.labels,
                    pool,
                    test,
                    initial_labels=settings.active.initial_labels,
                    budget=settings.active.budget,
                    batch_size=settings.active.batch_size,
                    seed=seed,
                    committee_size=settings.active.committee,
                    evaluate=score_pair,
                )
            )

    # The target is what random sampling reaches with the whole budget: the question a shop asks
    # is "how many fewer radiographs for the same model?", not "how much better at full budget?".
    random_runs = [run for run in runs if run.strategy == "random"]
    target = float(np.nanmean([run.average_precision[-1] for run in random_runs]))

    summary: dict[str, Any] = {"target_average_precision": target, "strategies": {}}
    for strategy in {run.strategy for run in runs}:
        strategy_runs = [run for run in runs if run.strategy == strategy]
        final = [run.average_precision[-1] for run in strategy_runs]
        needed = [labels_to_reach(run, target) for run in strategy_runs]
        summary["strategies"][strategy] = {
            "final_average_precision": float(np.nanmean(final)),
            "final_average_precision_spread": float(np.nanstd(final)),
            "labels_to_match_random": (
                float(np.mean([value for value in needed if value is not None]))
                if any(value is not None for value in needed)
                else None
            ),
            "runs_that_never_matched": sum(1 for value in needed if value is None),
            "positives_bought": float(np.mean([run.positives_bought[-1] for run in strategy_runs])),
        }
    summary["runs"] = [row for run in runs for row in run.as_rows()]
    return summary


def inspection_policies(prepared: Prepared, settings: Settings) -> dict[str, Any]:
    """Calibrate a threshold with a guarantee, then see what it does on the future."""
    train, calibration, test = (
        prepared.split.train,
        prepared.split.calibration,
        prepared.split.test,
    )
    model = GradientBoosted().fit(prepared.matrix.values[train], prepared.labels[train])
    calibration_scores = model.predict_proba(prepared.matrix.values[calibration])
    test_scores = model.predict_proba(prepared.matrix.values[test])

    controlled = control_miss_rate(
        calibration_scores,
        prepared.labels[calibration],
        max_miss_rate=settings.risk.max_miss_rate,
        delta=settings.risk.delta,
    )
    naive = naive_threshold(
        calibration_scores,
        prepared.labels[calibration],
        max_miss_rate=settings.risk.max_miss_rate,
    )

    policies: list[PolicyCost] = [
        cost_of_policy(
            "inspect everything",
            np.ones(test.size, dtype=bool),
            prepared.labels[test],
            settings.risk,
        ),
        cost_of_policy(
            "inspect nothing",
            np.zeros(test.size, dtype=bool),
            prepared.labels[test],
            settings.risk,
        ),
        cost_of_policy(
            "random 25%",
            np.random.default_rng(7).random(test.size) < 0.25,
            prepared.labels[test],
            settings.risk,
        ),
        cost_of_policy(
            "naive threshold",
            test_scores >= naive,
            prepared.labels[test],
            settings.risk,
        ),
        cost_of_policy(
            "risk-controlled",
            test_scores >= controlled.threshold,
            prepared.labels[test],
            settings.risk,
        ),
    ]
    cheapest_cut, cheapest = cheapest_threshold(test_scores, prepared.labels[test], settings.risk)
    cheapest = cost_of_policy(
        "cheapest (hindsight)", test_scores >= cheapest_cut, prepared.labels[test], settings.risk
    )
    policies.append(cheapest)

    naive_miss, naive_load = measure_miss_rate(test_scores, prepared.labels[test], naive)
    controlled_miss, controlled_load = measure_miss_rate(
        test_scores, prepared.labels[test], controlled.threshold
    )

    # Group-conditional control: the marginal promise can hide a group that is missed far more.
    groups = _thickness_bands(prepared.frame)
    group_thresholds = control_miss_rate_by_group(
        calibration_scores,
        prepared.labels[calibration],
        groups[calibration],
        max_miss_rate=settings.risk.max_miss_rate,
        delta=settings.risk.delta,
    )
    inspected_by_group = group_thresholds.apply(test_scores, groups[test])
    group_rows = []
    for band in np.unique(groups[test]):
        mask = groups[test] == band
        marginal_miss, marginal_load = measure_miss_rate(
            test_scores[mask], prepared.labels[test][mask], controlled.threshold
        )
        mondrian_defects = prepared.labels[test][mask].astype(bool)
        mondrian_escapes = float((mondrian_defects & ~inspected_by_group[mask]).sum())
        mondrian_missed = (
            mondrian_escapes / float(mondrian_defects.sum()) if mondrian_defects.sum() else 0.0
        )
        group_rows.append(
            {
                "band": str(band),
                "welds": int(mask.sum()),
                "defects": int(prepared.labels[test][mask].sum()),
                "marginal_miss_rate": marginal_miss,
                "marginal_inspection_rate": marginal_load,
                "mondrian_miss_rate": mondrian_missed,
                "mondrian_inspection_rate": float(inspected_by_group[mask].mean()),
                "has_own_threshold": str(band) in group_thresholds.thresholds,
            }
        )

    # What each level of promise costs: the number a quality manager can actually choose from.
    ladder = []
    for level in settings.risk.ladder:
        rung = control_miss_rate(
            calibration_scores,
            prepared.labels[calibration],
            max_miss_rate=level,
            delta=settings.risk.delta,
        )
        miss, load = measure_miss_rate(test_scores, prepared.labels[test], rung.threshold)
        rung_cost = cost_of_policy(
            f"miss at most {level:.0%}",
            test_scores >= rung.threshold,
            prepared.labels[test],
            settings.risk,
        )
        ladder.append(
            {
                "max_miss_rate": level,
                "threshold": rung.threshold,
                "calibration_miss_rate": rung.calibration_miss_rate,
                "bound": rung.bound,
                "test_miss_rate": miss,
                "test_inspection_rate": load,
                "cost_gbp": rung_cost.total_cost_gbp,
                "defects_missed": rung_cost.defects_missed,
            }
        )

    mondrian_cost = cost_of_policy(
        "risk-controlled by group", inspected_by_group, prepared.labels[test], settings.risk
    )
    policies.append(mondrian_cost)

    return {
        "controlled": {
            "threshold": controlled.threshold,
            "calibration_miss_rate": controlled.calibration_miss_rate,
            "bound": controlled.bound,
            "limit": controlled.max_miss_rate,
            "delta": controlled.delta,
            "inspects_everything": controlled.inspects_everything,
            "test_miss_rate": controlled_miss,
            "test_inspection_rate": controlled_load,
        },
        "naive": {
            "threshold": naive,
            "test_miss_rate": naive_miss,
            "test_inspection_rate": naive_load,
        },
        "policies": [policy.__dict__ for policy in policies],
        "policy_objects": policies,
        "groups": group_rows,
        "ladder": ladder,
        "test_scores": test_scores,
        "calibration_scores": calibration_scores,
    }


def _thickness_bands(frame: pd.DataFrame) -> np.ndarray:
    thickness = frame["joint_thickness_mm"].to_numpy()
    return np.where(
        thickness < 8, "thin (<8mm)", np.where(thickness < 16, "medium (8-16mm)", "thick (16mm+)")
    )


def drift_experiment(prepared: Prepared, settings: Settings) -> dict[str, Any]:
    """What the new wire supplier did to the process, and to the promise."""
    frame = prepared.frame
    change = settings.data.supplier_change_month
    before = np.flatnonzero(frame["month_index"].to_numpy() < change)
    after = np.flatnonzero(frame["month_index"].to_numpy() >= change)

    feature_index = [prepared.matrix.columns.index(column) for column in FEATURE_COLUMNS]
    findings = compare_periods(
        prepared.matrix.values[np.ix_(before, feature_index)],
        prepared.matrix.values[np.ix_(after, feature_index)],
        FEATURE_COLUMNS,
    )

    # Calibrate on welds from before the change only, then use it after: the realistic failure.
    train_before = before[: int(before.size * 0.7)]
    calibrate_before = before[int(before.size * 0.7) :]
    model = GradientBoosted().fit(
        prepared.matrix.values[train_before], prepared.labels[train_before]
    )
    stale = control_miss_rate(
        model.predict_proba(prepared.matrix.values[calibrate_before]),
        prepared.labels[calibrate_before],
        max_miss_rate=settings.risk.max_miss_rate,
        delta=settings.risk.delta,
    )
    after_scores = model.predict_proba(prepared.matrix.values[after])
    stale_miss, stale_load = measure_miss_rate(
        after_scores, prepared.labels[after], stale.threshold
    )

    # Recalibrate on the first month after the change, which is what a monitor would trigger.
    first_after = after[prepared.frame["month_index"].to_numpy()[after] == change]
    rest_after = after[prepared.frame["month_index"].to_numpy()[after] > change]
    refreshed = control_miss_rate(
        model.predict_proba(prepared.matrix.values[first_after]),
        prepared.labels[first_after],
        max_miss_rate=settings.risk.max_miss_rate,
        delta=settings.risk.delta,
    )
    refreshed_miss, refreshed_load = measure_miss_rate(
        model.predict_proba(prepared.matrix.values[rest_after]),
        prepared.labels[rest_after],
        refreshed.threshold,
    )

    # The same experiment again with the wire reel's supplier hidden, because plenty of shops do
    # not record which reel a weld came off. The model then cannot see the change at all, and the
    # promise has nothing holding it up: this is concept drift rather than covariate drift.
    blind_columns = [
        index
        for index, column in enumerate(prepared.matrix.columns)
        if not column.startswith("wire_supplier=")
    ]
    blind_values = prepared.matrix.values[:, blind_columns]
    blind_model = GradientBoosted().fit(blind_values[train_before], prepared.labels[train_before])
    blind_stale = control_miss_rate(
        blind_model.predict_proba(blind_values[calibrate_before]),
        prepared.labels[calibrate_before],
        max_miss_rate=settings.risk.max_miss_rate,
        delta=settings.risk.delta,
    )
    blind_miss, blind_load = measure_miss_rate(
        blind_model.predict_proba(blind_values[after]),
        prepared.labels[after],
        blind_stale.threshold,
    )
    # Thin joints are where the new wire actually bites, so that is where to look.
    thin = after[prepared.frame["joint_thickness_mm"].to_numpy()[after] < 8.0]
    blind_thin_miss, blind_thin_load = measure_miss_rate(
        blind_model.predict_proba(blind_values[thin]),
        prepared.labels[thin],
        blind_stale.threshold,
    )

    # A sharper test of the assumption. Calibrating on the cells that weld well and using the
    # threshold on the cell that does not is a plain breach of exchangeability — the welds it is
    # applied to are not like the welds it was calibrated on — and it is the mistake a rollout
    # makes without noticing, by piloting on one line and then going shop-wide.
    machines = prepared.frame["machine_id"].to_numpy()
    good_cells = np.flatnonzero(np.isin(machines, ["0", "2", "5"]))
    worst_cell = np.flatnonzero(machines == "3")
    good_train = good_cells[: int(good_cells.size * 0.7)]
    good_calibrate = good_cells[int(good_cells.size * 0.7) :]
    cell_model = GradientBoosted().fit(
        prepared.matrix.values[good_train], prepared.labels[good_train]
    )
    calibration_cell_scores = cell_model.predict_proba(prepared.matrix.values[good_calibrate])
    new_cell_scores = cell_model.predict_proba(prepared.matrix.values[worst_cell])
    rollout_levels = []
    # At two promise levels, because the answer differs: a strict promise inspects most welds and
    # survives almost anything, while a loose one is selective and has further to fall.
    for level in (settings.risk.max_miss_rate, max(settings.risk.ladder)):
        cell_threshold = control_miss_rate(
            calibration_cell_scores,
            prepared.labels[good_calibrate],
            max_miss_rate=level,
            delta=settings.risk.delta,
        )
        cell_miss, cell_load = measure_miss_rate(
            new_cell_scores, prepared.labels[worst_cell], cell_threshold.threshold
        )
        same_cell_miss, same_cell_load = measure_miss_rate(
            calibration_cell_scores, prepared.labels[good_calibrate], cell_threshold.threshold
        )
        rollout_levels.append(
            {
                "promise": level,
                "threshold": cell_threshold.threshold,
                "same_cells_miss_rate": same_cell_miss,
                "same_cells_inspection_rate": same_cell_load,
                "new_cell_miss_rate": cell_miss,
                "new_cell_inspection_rate": cell_load,
                "promise_held": cell_miss <= level,
            }
        )

    return {
        "defect_rate_before": float(prepared.labels[before].mean()),
        "defect_rate_after": float(prepared.labels[after].mean()),
        "findings": [finding.__dict__ for finding in findings],
        "finding_objects": findings,
        "stale": {
            "threshold": stale.threshold,
            "calibration_miss_rate": stale.calibration_miss_rate,
            "miss_rate_after_change": stale_miss,
            "inspection_rate_after_change": stale_load,
        },
        "refreshed": {
            "threshold": refreshed.threshold,
            "miss_rate_after_change": refreshed_miss,
            "inspection_rate_after_change": refreshed_load,
        },
        "blind_to_supplier": {
            "threshold": blind_stale.threshold,
            "calibration_miss_rate": blind_stale.calibration_miss_rate,
            "miss_rate_after_change": blind_miss,
            "inspection_rate_after_change": blind_load,
            "thin_joint_miss_rate_after_change": blind_thin_miss,
            "thin_joint_inspection_rate": blind_thin_load,
        },
        "cell_rollout": {
            "levels": rollout_levels,
            "new_cell_defect_rate": float(prepared.labels[worst_cell].mean()),
            "calibration_defect_rate": float(prepared.labels[good_calibrate].mean()),
        },
        "limit": settings.risk.max_miss_rate,
    }
