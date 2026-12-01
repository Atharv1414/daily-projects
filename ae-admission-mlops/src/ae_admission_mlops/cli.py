"""Command-line interface.

ae-mlops simulate                 replay the 2026 lifecycle, write reports/
ae-mlops validate --month 2026-07 run the data contract on one month
ae-mlops registry                 list versions and the champion
ae-mlops audit                    print the alias audit log
ae-mlops rollback --reason TEXT   point the champion back at its predecessor
ae-mlops score --json '{...}'     score one attendance with the champion
ae-mlops drift --month 2026-07    drift of one month against the champion's reference
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from pydantic import ValidationError

from .config import Settings
from .drift import feature_drift, overall_status, psi_numeric
from .exceptions import MlopsError
from .generator import generate_month
from .lifecycle import _load_reference, run_lifecycle
from .registry import ModelRegistry
from .reporting import write_report
from .schemas import RiskResponse, TriageAttendance
from .validation import validate


def _cmd_simulate(settings: Settings, args: argparse.Namespace) -> int:
    result = run_lifecycle(settings, args.start, args.end)
    summary = write_report(result, Path(args.reports))
    frame = result.as_frame()
    columns = [
        "month",
        "candidate",
        "gate",
        "champion",
        "live_auroc",
        "live_ece",
        "drift_status",
        "action",
    ]
    print(frame[columns].to_string(index=False))
    print(json.dumps(summary, indent=2))
    return 0


def _cmd_validate(settings: Settings, args: argparse.Namespace) -> int:
    raw = generate_month(
        pd.Period(args.month, freq="M"), settings.attendances_per_month, settings.seed
    )
    _, report = validate(raw)
    print(report.summary())
    for issue in report.issues:
        print(
            f"  [{issue.severity}] {issue.check} {issue.column}: {issue.detail}"
            + (f" ({issue.rows} rows)" if issue.rows else "")
        )
    print("null rates:", json.dumps(report.null_rates))
    return 0 if report.ok else 1


def _cmd_registry(settings: Settings, _: argparse.Namespace) -> int:
    registry = ModelRegistry(settings.registry_dir)
    champion = registry.alias("champion")
    for entry in registry.versions():
        meta = entry.metadata
        marker = "*" if entry.version == champion else " "
        print(
            f"{marker} {entry.version}  {meta['model_kind']:<8}  for {meta['trained_for_month']}"
            f"  hold-out AUROC {meta['holdout_metrics']['auroc']:.4f}"
            f"  data {meta['train_fingerprint'][:12]}  gate "
            f"{'pass' if meta['gate']['promote'] else 'fail'}"
        )
    print(f"champion: {champion}")
    return 0


def _cmd_audit(settings: Settings, _: argparse.Namespace) -> int:
    for entry in ModelRegistry(settings.registry_dir).audit_log():
        if entry["event"] == "alias":
            print(
                f"{entry['at']}  {entry['alias']}: {entry['previous']} -> {entry['version']}"
                f"  ({entry['reason']})"
            )
    return 0


def _cmd_rollback(settings: Settings, args: argparse.Namespace) -> int:
    registry = ModelRegistry(settings.registry_dir)
    before = registry.alias("champion")
    target = registry.rollback("champion", args.reason)
    print(f"champion rolled back: {before} -> {target}")
    return 0


def _cmd_score(settings: Settings, args: argparse.Namespace) -> int:
    try:
        attendance = TriageAttendance.model_validate_json(args.json)
    except ValidationError as error:
        print(error, file=sys.stderr)
        return 2
    registry = ModelRegistry(settings.registry_dir)
    version = registry.alias("champion")
    if version is None:
        print("no champion: run `ae-mlops simulate` first", file=sys.stderr)
        return 1
    probability = float(registry.load(version).predict_proba(attendance.to_frame())[0])
    response = RiskResponse(
        attendance_id=attendance.attendance_id,
        model_version=version,
        admission_probability=round(probability, 4),
        flag_for_bed_team=probability >= args.threshold,
    )
    print(response.model_dump_json(indent=2))
    return 0


def _cmd_drift(settings: Settings, args: argparse.Namespace) -> int:
    registry = ModelRegistry(settings.registry_dir)
    version = registry.alias("champion")
    if version is None:
        print("no champion: run `ae-mlops simulate` first", file=sys.stderr)
        return 1
    month = pd.Period(args.month, freq="M")
    live, _ = validate(generate_month(month, settings.attendances_per_month, settings.seed))
    reference = _load_reference(registry, version)
    drifts = feature_drift(reference, live, settings.drift)
    model = registry.load(version)
    prediction_psi = psi_numeric(model.predict_proba(reference), model.predict_proba(live))
    print(f"{'feature':<24}{'PSI':>8}{'null ref':>10}{'null now':>10}  status")
    for d in sorted(drifts, key=lambda d: -d.psi):
        print(
            f"{d.feature:<24}{d.psi:>8.4f}{d.missing_rate_reference:>10.3f}"
            f"{d.missing_rate_current:>10.3f}  {d.status}"
        )
    print(
        f"prediction PSI {prediction_psi:.4f}; overall: "
        f"{overall_status(drifts, prediction_psi, settings.drift)}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ae-mlops", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    simulate = sub.add_parser("simulate")
    simulate.add_argument("--start", default="2026-01")
    simulate.add_argument("--end", default="2026-12")
    simulate.add_argument("--reports", default="reports")
    validate_cmd = sub.add_parser("validate")
    validate_cmd.add_argument("--month", required=True)
    sub.add_parser("registry")
    sub.add_parser("audit")
    rollback = sub.add_parser("rollback")
    rollback.add_argument("--reason", required=True)
    score = sub.add_parser("score")
    score.add_argument("--json", required=True)
    score.add_argument("--threshold", type=float, default=0.5)
    drift = sub.add_parser("drift")
    drift.add_argument("--month", required=True)
    return parser


COMMANDS = {
    "simulate": _cmd_simulate,
    "validate": _cmd_validate,
    "registry": _cmd_registry,
    "audit": _cmd_audit,
    "rollback": _cmd_rollback,
    "score": _cmd_score,
    "drift": _cmd_drift,
}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings()
    try:
        return COMMANDS[args.command](settings, args)
    except MlopsError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
