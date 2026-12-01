"""gta6-launch: refresh the data, check it, run the SQL, print the headline numbers, or build every output."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="gta6-launch", description=__doc__)
    ap.add_argument("command", choices=["fetch", "check", "summary", "sql", "build"])
    ap.add_argument("--out", type=Path, default=ROOT)
    args = ap.parse_args(argv)

    if args.command == "fetch":
        from gta6_launch import fetch

        for p in fetch.fetch_all(args.out / "data"):
            print(f"data    {p.relative_to(args.out)}")
        return 0

    from gta6_launch import charts, dashboard, quality, report, workbook

    checks = quality.run()
    if args.command == "check" or not all(c.passed for c in checks):
        for c in checks:
            print(f"{'PASS' if c.passed else 'FAIL'}  {c.area}: {c.check} ({c.evidence})")
        return 0 if all(c.passed for c in checks) else 1

    if args.command == "sql":
        from gta6_launch import warehouse

        for name, df in warehouse.run_all().items():
            print(f"\n-- sql/{name}.sql\n{df.to_string(index=False)}")
        return 0

    if args.command == "summary":
        for k, val in report.key_numbers().items():
            print(f"{k:24} {val:,.3f}")
        return 0

    xlsx = workbook.build(args.out / "reports" / "gta6_launch_economics.xlsx")
    print(f"model   {xlsx.relative_to(args.out)}")
    for p in charts.build_all(args.out / "docs" / "images"):
        print(f"chart   {p.relative_to(args.out)}")
    docs = args.out / "docs"
    for name, text in (
        ("BRIEFING.md", report.briefing()),
        ("SOURCES.md", report.sources()),
        ("ASSUMPTIONS.md", report.assumptions()),
        ("DATA_QUALITY.md", quality.markdown(checks)),
    ):
        (docs / name).write_text(text, encoding="utf-8")
        print(f"doc     docs/{name}")
    page = dashboard.build(args.out / "site" / "index.html")
    print(f"site    {page.relative_to(args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
