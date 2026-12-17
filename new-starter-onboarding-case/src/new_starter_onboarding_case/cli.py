"""`onboarding-case build` runs everything and writes docs/; `summary` prints the headline."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import Settings
from .pipeline import run
from .report import gbp, headline, pct, write

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="onboarding-case")
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", help="run the analysis and write the business case")
    build.add_argument("--out", type=Path, default=ROOT / "docs")
    sub.add_parser("summary", help="print the headline numbers")
    sample = sub.add_parser("sample", help="write the first 60 cases of the raw log as CSV")
    sample.add_argument("--out", type=Path, default=ROOT / "data" / "sample_event_log.csv")
    args = parser.parse_args(argv)

    if args.command == "sample":
        from .datagen import generate

        raw, _ = generate(Settings())
        keep = sorted(raw["case_id"].unique())[:60]
        raw[raw["case_id"].isin(keep)].sort_values(["case_id", "timestamp"]).to_csv(
            args.out, index=False
        )
        print(f"wrote {args.out}")
        return

    results = run()
    h = headline(results)
    o = results.outcomes
    cal = results.calibration
    print(f"Cases mined: {len(results.cases):,} ({len(results.log):,} clean events)")
    print(
        f"Median days to start: {o['median_days_to_start']:.0f} (standard 14); "
        f"on time {pct(o['on_time'])}; ready on day one {pct(o['day_one_ready'])}"
    )
    print(
        f"Withdrew: {o['withdrew']} ({pct(o['withdrawal_rate'], 1)}); weekly withdrawal odds x"
        f"{o['withdraw_per_week'].odds_ratio:.2f}"
    )
    print(
        f"90-day attrition: {pct(o['comparison'].ready_rate, 1)} ready vs "
        f"{pct(o['comparison'].not_ready_rate, 1)} not ready "
        f"(OR {o['not_ready_or'].odds_ratio:.2f})"
    )
    print(f"Distinct variants: {len(results.variants):,}; conformance {pct(results.conformance)}")
    print("\nSimulation (days to start / ready on day one):")
    print(cal.round(3).to_string())
    print("\nAnnual benefit at full adoption:")
    for k, v in results.benefits.items():
        print(f"  {k:32} {gbp(v):>8}")
    print(
        f"\nNPV {gbp(h['npv'])} (cash only {gbp(h['cash_npv'])}), IRR {pct(h['irr'])}, "
        f"payback {h['payback']:.0f} months"
    )
    print(
        f"Monte Carlo: P(NPV > 0) = {pct(h['p_positive'])}, P5 {gbp(h['mc_p5'])}, "
        f"P50 {gbp(h['mc_p50'])}, P95 {gbp(h['mc_p95'])}"
    )
    print("\nScenarios:")
    print(results.scenarios.round(3).to_string(index=False))
    if args.command == "build":
        for path in write(results, args.out):
            print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
