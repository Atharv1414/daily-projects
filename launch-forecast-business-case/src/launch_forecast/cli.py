"""launch-forecast: build the Excel model, charts and the written business case."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from launch_forecast import model as M
from launch_forecast import report, workbook

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="launch-forecast", description=__doc__)
    ap.add_argument("command", choices=["build", "case", "scenarios"])
    ap.add_argument("--out", type=Path, default=ROOT)
    args = ap.parse_args(argv)
    if args.command == "scenarios":
        for name, inp in M.SCENARIOS.items():
            f = M.forecast(inp)
            print(
                f"{name:5}  peak £{f.peak_revenue / 1e6:5.1f}m in {f.peak_year}   NPV £{f.npv / 1e6:6.1f}m   "
                f"payback {f.payback_year or 'none'}"
            )
        return 0
    mc = M.monte_carlo()
    if args.command == "case":
        print(report.business_case(mc))
        return 0
    wb = workbook.build(args.out / "model" / "hx201_launch_forecast.xlsx")
    print(f"model   {wb.relative_to(args.out)}")
    for p in report.charts(args.out / "docs" / "images", mc):
        print(f"chart   {p.relative_to(args.out)}")
    case = args.out / "docs" / "BUSINESS_CASE.md"
    case.write_text(report.business_case(mc), encoding="utf-8")
    print(f"case    {case.relative_to(args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
