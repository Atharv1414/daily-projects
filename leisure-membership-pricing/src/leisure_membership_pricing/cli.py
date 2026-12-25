"""pricing-review summary | build | sample | export"""

from __future__ import annotations

import argparse
from pathlib import Path

from . import charts, datagen, report
from .pipeline import run

PROJECT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pricing-review",
        description="Membership pricing review for an invented leisure trust: pilot evaluation, "
        "gym crowding and a 12-month options appraisal.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("summary", help="print the headline numbers")
    b = sub.add_parser("build", help="regenerate docs/RECOMMENDATIONS.md and docs/charts/")
    b.add_argument("--docs", type=Path, default=PROJECT / "docs")
    s = sub.add_parser("sample", help="write small sample extracts to data/")
    s.add_argument("--out", type=Path, default=PROJECT / "data")
    s.add_argument("--rows", type=int, default=400)
    e = sub.add_parser("export", help="write the full synthetic extracts as CSV")
    e.add_argument("--out", type=Path, default=PROJECT / "output")
    args = parser.parse_args(argv)

    if args.command == "summary":
        print("\n".join(report.summary_lines(run())))
    elif args.command == "build":
        r = run()
        args.docs.mkdir(parents=True, exist_ok=True)
        for path in charts.build(r, args.docs / "charts"):
            print(f"wrote {path.relative_to(args.docs.parent)}")
        (args.docs / "RECOMMENDATIONS.md").write_text(report.build(r), encoding="utf-8")
        print(f"wrote {(args.docs / 'RECOMMENDATIONS.md').relative_to(args.docs.parent)}")
    elif args.command == "sample":
        ex = datagen.generate()
        ex.spells = ex.spells.head(args.rows)
        datagen.write(ex, args.out)
        print(f"wrote sample extracts to {args.out}")
    else:
        datagen.write(datagen.generate(), args.out)
        print(f"wrote full extracts to {args.out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
