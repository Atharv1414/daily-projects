"""commercial-pack: build the monthly UK & Ireland commercial performance pack."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from commercial_pack import data, pack

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="commercial-pack", description=__doc__)
    ap.add_argument("command", choices=["build", "commentary"])
    ap.add_argument("--month", type=int, default=10, help="last month of the year to date (1-12)")
    ap.add_argument("--out", type=Path, default=ROOT)
    args = ap.parse_args(argv)
    if not 1 <= args.month <= 10:
        ap.error("the sample data runs from January to October")
    ds = data.generate(last_month=args.month)
    if args.command == "commentary":
        print(pack.commentary(ds, args.month))
        return 0
    for p in pack.charts(ds, args.month, args.out / "docs" / "images"):
        print(f"chart       {p.relative_to(args.out)}")
    wb = pack.workbook(ds, args.month, args.out / "reports" / "commercial_pack.xlsx")
    print(f"workbook    {wb.relative_to(args.out)}")
    c = args.out / "docs" / "COMMENTARY.md"
    c.write_text(pack.commentary(ds, args.month), encoding="utf-8")
    print(f"commentary  {c.relative_to(args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
