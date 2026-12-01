"""gta6-launch: refresh the data, print the headline numbers, or build the charts, workbook and briefing."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="gta6-launch", description=__doc__)
    ap.add_argument("command", choices=["fetch", "summary", "build"])
    ap.add_argument("--out", type=Path, default=ROOT)
    args = ap.parse_args(argv)

    if args.command == "fetch":
        from gta6_launch import fetch

        for p in fetch.fetch_all(args.out / "data"):
            print(f"data    {p.relative_to(args.out)}")
        return 0

    from gta6_launch import charts, report, workbook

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
    ):
        (docs / name).write_text(text, encoding="utf-8")
        print(f"doc     docs/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
