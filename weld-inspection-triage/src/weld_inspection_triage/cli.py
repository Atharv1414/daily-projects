"""`weld-triage`: run the experiments and print what they found."""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

from .charts import (
    capture_curve,
    drift_over_time,
    group_miss_rates,
    label_efficiency,
    miss_rate_tradeoff,
    reliability,
)
from .config import Settings
from .costs import compare_policies
from .data import defect_rate_by_month
from .drift import render_findings
from .pipeline import (
    compare_models,
    drift_experiment,
    inspection_policies,
    labelling_experiment,
    leakage_demonstration,
    prepare,
)


def _settings(args: argparse.Namespace) -> Settings:
    settings = Settings()
    if args.welds:
        settings = settings.with_welds(args.welds)
    if args.budget:
        settings = replace(settings, active=replace(settings.active, budget=args.budget))
    if args.seeds:
        settings = replace(
            settings, active=replace(settings.active, seeds=tuple(range(args.seeds)))
        )
    if args.output:
        settings = replace(settings, output_dir=Path(args.output))
    return settings


def command_data(settings: Settings) -> int:
    prepared = prepare(settings)
    frame = prepared.frame
    print(f"Pellhurst Fabrication: {len(frame):,} welds over {settings.data.months} months")
    print(f"  defective: {frame['is_defective'].sum():,} ({frame['is_defective'].mean():.2%})")
    print(
        f"  batches: {frame['batch_id'].nunique():,}, machines: {frame['machine_id'].nunique()}, "
        f"operators: {frame['operator_id'].nunique()}"
    )
    sizes = prepared.split.sizes()
    print(
        f"  split: train {sizes['train']:,}, calibration {sizes['calibration']:,}, "
        f"future test {sizes['test']:,}"
    )
    print("\n  month  welds   defect rate  wire")
    for row in defect_rate_by_month(frame).itertuples():
        print(f"  {row.month_index:>5}  {row.welds:>6,}  {row.defect_rate:>10.2%}  {row.wire}")
    return 0


def command_model(settings: Settings) -> int:
    prepared = prepare(settings)
    results = compare_models(prepared, settings)
    print(
        f"Judged on {prepared.split.sizes()['test']:,} welds laid after the training period "
        f"({results['defect_rate_test']:.2%} defective)\n"
    )
    print(
        f"  {'model':<22}{'avg precision':>16}{'95% interval':>20}{'ROC AUC':>10}"
        f"{'defects at 10%':>16}{'at 25%':>9}"
    )
    for name, scores in results["models"].items():
        low = scores["average_precision_low"]
        high = scores["average_precision_high"]
        interval = f"[{low:.3f}, {high:.3f}]"
        print(
            f"  {name:<22}{scores['average_precision']:>16.3f}{interval:>20}"
            f"{scores['roc_auc']:>10.3f}{scores['defects_caught_at_10pct']:>15.1%}"
            f"{scores['defects_caught_at_25pct']:>9.1%}"
        )
    difference = results["gradient_boosting_minus_rule"]
    print(
        f"\n  Gradient boosting beats the shop's heat-input rule by "
        f"{difference['average_precision_difference']:.3f} average precision "
        f"(95% paired bootstrap {difference['ci_low']:.3f} to {difference['ci_high']:.3f})"
    )
    calibration = results["calibration"]
    print(
        f"  Calibration: Brier {calibration['brier']:.4f}, "
        f"expected calibration error {calibration['expected_calibration_error']:.4f}"
    )

    leakage = leakage_demonstration(prepared, settings)
    print(
        "\n  Split by batch and time, against split at random (lift over inspecting at random,"
        " since the two test sets have different defect rates):"
    )
    print(
        f"    batch + time: lift {leakage['grouped_temporal_lift']:.2f}x "
        f"(AP {leakage['grouped_temporal_average_precision']:.3f} on a "
        f"{leakage['grouped_temporal_base_rate']:.2%} base rate, "
        f"ROC AUC {leakage['grouped_temporal_roc_auc']:.3f})"
    )
    print(
        f"    random:       lift {leakage['random_split_lift']:.2f}x "
        f"(AP {leakage['random_split_average_precision']:.3f} on a "
        f"{leakage['random_split_base_rate']:.2%} base rate, "
        f"ROC AUC {leakage['random_split_roc_auc']:.3f})"
    )
    print(f"    difference:   {leakage['lift_inflation']:+.2f}x")
    return 0


def command_labels(settings: Settings) -> int:
    started = time.time()
    prepared = prepare(settings)
    results = labelling_experiment(prepared, settings)
    print(
        f"Label budget {settings.active.budget:,} radiographs at "
        f"£{settings.risk.inspection_cost_gbp:,.0f} each, "
        f"{len(settings.active.seeds)} seeds, batches of {settings.active.batch_size}\n"
    )
    print(
        f"  {'strategy':<24}{'avg precision':>15}{'spread':>9}{'positives':>11}"
        f"{'labels to match random':>25}"
    )
    ordered = sorted(
        results["strategies"].items(),
        key=lambda item: -item[1]["final_average_precision"],
    )
    for name, row in ordered:
        needed = row["labels_to_match_random"]
        needed_text = f"{needed:,.0f}" if needed is not None else "never"
        print(
            f"  {name:<24}{row['final_average_precision']:>15.3f}"
            f"{row['final_average_precision_spread']:>9.3f}"
            f"{row['positives_bought']:>11.0f}{needed_text:>25}"
        )
    print(
        f"\n  Target to match: {results['target_average_precision']:.3f}, "
        f"what random sampling reaches with all {settings.active.budget:,} labels."
    )
    print(f"  Ran in {time.time() - started:.0f}s")
    return 0


def command_inspect(settings: Settings) -> int:
    prepared = prepare(settings)
    results = inspection_policies(prepared, settings)
    controlled = results["controlled"]
    naive = results["naive"]
    print(
        f"Promise: at most {controlled['limit']:.0%} of defective welds go out unchecked, with "
        f"{1 - controlled['delta']:.0%} confidence\n"
    )
    print(
        f"  Risk-controlled threshold {controlled['threshold']:.4f}: calibration miss rate "
        f"{controlled['calibration_miss_rate']:.2%}, bounded at {controlled['bound']:.2%}"
    )
    print(
        f"  On the future: missed {controlled['test_miss_rate']:.2%} of defects, inspected "
        f"{controlled['test_inspection_rate']:.1%} of welds"
    )
    print(
        f"  Naive threshold {naive['threshold']:.4f} (measured, not bounded): missed "
        f"{naive['test_miss_rate']:.2%}, inspected {naive['test_inspection_rate']:.1%}"
    )
    print("\n  What each promise costs")
    print(
        f"  {'promise':<22}{'threshold':>11}{'inspected':>12}{'missed':>10}"
        f"{'defects out':>13}{'cost':>13}"
    )
    for rung in results["ladder"]:
        print(
            f"  miss at most {rung['max_miss_rate']:>5.0%}    {rung['threshold']:>11.4f}"
            f"{rung['test_inspection_rate']:>11.1%}{rung['test_miss_rate']:>10.2%}"
            f"{rung['defects_missed']:>13,}{rung['cost_gbp']:>13,.0f}"
        )

    print("\n" + compare_policies(results["policy_objects"]))

    print("\n  By joint thickness, one threshold for all against a threshold per group")
    print(
        f"  {'band':<18}{'welds':>8}{'defects':>9}{'missed (one)':>14}{'missed (per group)':>20}"
        f"{'inspected (per group)':>23}"
    )
    for row in results["groups"]:
        print(
            f"  {row['band']:<18}{row['welds']:>8,}{row['defects']:>9,}"
            f"{row['marginal_miss_rate']:>13.2%}{row['mondrian_miss_rate']:>19.2%}"
            f"{row['mondrian_inspection_rate']:>22.1%}"
        )
    return 0


def command_drift(settings: Settings) -> int:
    prepared = prepare(settings)
    results = drift_experiment(prepared, settings)
    print(
        f"Defect rate before the supplier change {results['defect_rate_before']:.2%}, "
        f"after {results['defect_rate_after']:.2%}\n"
    )
    print(render_findings(results["finding_objects"]))
    stale = results["stale"]
    refreshed = results["refreshed"]
    print(
        f"\n  A threshold calibrated before the change promised "
        f"{results['limit']:.0%} and delivered {stale['miss_rate_after_change']:.2%} after it, "
        f"inspecting {stale['inspection_rate_after_change']:.1%} of welds."
    )
    print(
        f"  Recalibrated on the first month after the change: "
        f"{refreshed['miss_rate_after_change']:.2%} missed, "
        f"{refreshed['inspection_rate_after_change']:.1%} inspected."
    )
    blind = results["blind_to_supplier"]
    print(
        f"\n  With the wire reel's supplier not recorded, the same promise delivered "
        f"{blind['miss_rate_after_change']:.2%} overall and "
        f"{blind['thin_joint_miss_rate_after_change']:.2%} on thin joints, which is where the new "
        f"wire bites."
    )
    rollout = results["cell_rollout"]
    print(
        f"\n  Calibrated on the cells that weld well (defect rate "
        f"{rollout['calibration_defect_rate']:.2%}), then used unchanged on cell 3 (defect rate "
        f"{rollout['new_cell_defect_rate']:.2%}):"
    )
    print(
        f"  {'promise':<12}{'missed there':>14}{'missed on cell 3':>19}"
        f"{'inspected on cell 3':>22}   held"
    )
    for level in rollout["levels"]:
        print(
            f"  {level['promise']:<11.0%}{level['same_cells_miss_rate']:>13.2%}"
            f"{level['new_cell_miss_rate']:>18.2%}{level['new_cell_inspection_rate']:>21.1%}"
            f"   {'yes' if level['promise_held'] else 'no'}"
        )
    return 0


def command_report(settings: Settings) -> int:
    started = time.time()
    output = settings.output_dir
    output.mkdir(parents=True, exist_ok=True)
    prepared = prepare(settings)

    models = compare_models(prepared, settings)
    leakage = leakage_demonstration(prepared, settings)
    policies = inspection_policies(prepared, settings)
    drift = drift_experiment(prepared, settings)
    labels = labelling_experiment(prepared, settings)

    test = prepared.split.test
    charts = [
        label_efficiency(
            labels["runs"], labels["target_average_precision"], output / "label_efficiency.png"
        ),
        capture_curve(prepared.labels[test], models["scores"], output / "capture_curve.png"),
        reliability(models["calibration"]["bins"], output / "reliability.png"),
        miss_rate_tradeoff(
            prepared.labels[test],
            policies["test_scores"],
            policies["controlled"]["threshold"],
            settings.risk.max_miss_rate,
            output / "miss_rate_tradeoff.png",
        ),
        drift_over_time(prepared.frame, settings.data.supplier_change_month, output / "drift.png"),
        group_miss_rates(
            policies["groups"], settings.risk.max_miss_rate, output / "group_miss_rates.png"
        ),
    ]

    metrics: dict[str, Any] = {
        "welds": int(len(prepared.frame)),
        "defect_rate": float(prepared.frame["is_defective"].mean()),
        "split": prepared.split.sizes(),
        "models": models["models"],
        "gradient_boosting_minus_rule": models["gradient_boosting_minus_rule"],
        "calibration": {
            "brier": models["calibration"]["brier"],
            "expected_calibration_error": models["calibration"]["expected_calibration_error"],
        },
        "leakage": leakage,
        "labelling": {
            "target_average_precision": labels["target_average_precision"],
            "strategies": labels["strategies"],
        },
        "inspection": {
            "controlled": policies["controlled"],
            "naive": policies["naive"],
            "policies": [
                {key: value for key, value in policy.items() if key != "policy_objects"}
                for policy in policies["policies"]
            ],
            "groups": policies["groups"],
        },
        "drift": {
            "defect_rate_before": drift["defect_rate_before"],
            "defect_rate_after": drift["defect_rate_after"],
            "stale": drift["stale"],
            "refreshed": drift["refreshed"],
            "blind_to_supplier": drift["blind_to_supplier"],
            "cell_rollout": drift["cell_rollout"],
            "findings": drift["findings"][:6],
        },
        "seconds": round(time.time() - started, 1),
    }
    metrics_path = output / "metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2, default=float), encoding="utf-8")

    print(
        f"Wrote {metrics_path} and {len(charts)} charts to {output}/ in {metrics['seconds']:.0f}s"
    )
    for chart in charts:
        print(f"  {chart}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="weld-triage",
        description="Which welds to inspect: active learning for the labels, conformal risk "
        "control for the production threshold.",
    )
    parser.add_argument(
        "command", choices=["data", "model", "labels", "inspect", "drift", "report"]
    )
    parser.add_argument("--welds", type=int, help="generate a smaller or larger shop")
    parser.add_argument("--budget", type=int, help="label budget for the active learning run")
    parser.add_argument("--seeds", type=int, help="how many seeds to average the labelling over")
    parser.add_argument("--output", help="where to write the report (default docs/)")
    args = parser.parse_args(argv)

    settings = _settings(args)
    np.random.seed(settings.data.seed)
    commands = {
        "data": command_data,
        "model": command_model,
        "labels": command_labels,
        "inspect": command_inspect,
        "drift": command_drift,
        "report": command_report,
    }
    return commands[args.command](settings)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
