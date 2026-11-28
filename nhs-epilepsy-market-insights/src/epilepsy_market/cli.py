"""epilepsy-market: build the charts, the stakeholder workbook and the insights memo."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from epilepsy_market import metrics as M
from epilepsy_market import outputs

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="epilepsy-market", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="run the data quality checks")
    sub.add_parser("all", help="charts, workbook and memo")
    sub.add_parser("memo", help="print the insights memo")
    ap.add_argument("--data", type=Path, default=M.DATA)
    ap.add_argument("--out", type=Path, default=ROOT)
    args = ap.parse_args(argv)

    df = M.load(args.data)
    checks = M.quality_checks(df)
    if args.cmd == "check":
        for name, ok, detail in checks:
            print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        return 0 if all(ok for _, ok, _ in checks) else 1
    if not all(ok for _, ok, _ in checks):
        print("data checks failed; run `epilepsy-market check`", file=sys.stderr)
        return 1
    if args.cmd == "memo":
        print(outputs.memo(df))
        return 0
    for p in outputs.charts(df, args.out / "docs" / "images"):
        print(f"chart    {p.relative_to(args.out)}")
    wb = outputs.workbook(df, args.out / "reports" / "epilepsy_market_pack.xlsx")
    print(f"workbook {wb.relative_to(args.out)}")
    memo = args.out / "docs" / "INSIGHTS.md"
    memo.write_text(outputs.memo(df), encoding="utf-8")
    print(f"memo     {memo.relative_to(args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
