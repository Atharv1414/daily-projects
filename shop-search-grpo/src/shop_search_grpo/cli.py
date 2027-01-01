"""Command line: search the shop, compare with the phrase book, or run the study again."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalogue import build_catalogue
from .rules import rule_filter
from .serve import SearchService

EXAMPLES = (
    "scarlet anorak for my wife no more than 150",
    "stompers anything but kestrel for the rain",
    "ultralight shelter less than 200 quid",
    "waterproof jacket under 120 pounds",
    "gents strides on a shoestring avoid vardy",
    "something nice for a picnic",
)


def _show(service: SearchService, text: str, limit: int) -> None:
    answer = service.search(text)
    book = rule_filter(text)
    print(f"\n{text!r}")
    print(f"  filters     {' · '.join(answer.chips) or 'none'}")
    print(f"  from        {answer.source}, confidence {answer.confidence:.2f}")
    if answer.unknown:
        print(f"  new words   {', '.join(answer.unknown)}")
    print(f"  phrase book {' '.join(book.to_tokens()) or 'nothing recognised'}")
    print(f"  products    {len(answer.products)}")
    for i in answer.products[:limit]:
        print(f"     {service.shop.describe(int(i))}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shop-search", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="turn a search into filters and products")
    search.add_argument("text", nargs="+")
    search.add_argument("--limit", type=int, default=3)
    commands.add_parser("demo", help="six searches, with the phrase book beside them")
    study = commands.add_parser("study", help="train everything again (needs the 'train' extra)")
    study.add_argument("--out", type=Path, default=Path("reports"))
    study.add_argument("--seeds", type=int, default=3)
    charts = commands.add_parser("charts", help="draw the charts from reports/results.json")
    charts.add_argument("--out", type=Path, default=Path("reports"))
    args = parser.parse_args(argv)

    if args.command == "study":
        try:
            from .experiment import Plan, run_study
        except ModuleNotFoundError:
            print("Training needs PyTorch: pip install -e '.[train]'", file=sys.stderr)
            return 2
        run_study(Plan(seeds=tuple(range(args.seeds))), args.out)
    if args.command in ("study", "charts"):
        from .charts import draw_charts

        draw_charts(json.loads((args.out / "results.json").read_text()), args.out)
        return 0

    service = SearchService.load(build_catalogue())
    try:
        for text in EXAMPLES if args.command == "demo" else [" ".join(args.text)]:
            _show(service, text, 1 if args.command == "demo" else args.limit)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
