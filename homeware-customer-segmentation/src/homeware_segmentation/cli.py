"""Command-line interface: ``homeware-segmentation {generate,analyse,recommend}``."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from homeware_segmentation.basket import association_rules, baskets, recommend
from homeware_segmentation.cleaning import clean_orders
from homeware_segmentation.data_generator import generate_orders
from homeware_segmentation.report import format_console, run_analysis, write_outputs


def _load(args: argparse.Namespace) -> pd.DataFrame:
    if args.input:
        return pd.read_csv(args.input, dtype={"invoice_no": str, "customer_id": str})
    return generate_orders(n_customers=args.customers, seed=args.seed)


def build_parser() -> argparse.ArgumentParser:
    """Argument parser with one sub-command per task."""
    parser = argparse.ArgumentParser(
        prog="homeware-segmentation",
        description="RFM segmentation, clustering and basket analysis for an online homeware retailer.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def data_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--input", type=Path, help="order-line CSV (default: generate synthetic data)")
        p.add_argument("--customers", type=int, default=4000, help="customers to generate (default 4000)")
        p.add_argument("--seed", type=int, default=42, help="random seed (default 42)")

    gen = sub.add_parser("generate", help="write synthetic order lines to CSV")
    gen.add_argument("--customers", type=int, default=4000)
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--out", type=Path, default=Path("output/orders.csv"))

    analyse = sub.add_parser("analyse", help="run the full analysis and write tables + charts")
    data_args(analyse)
    analyse.add_argument("--out", type=Path, default=Path("output"), help="folder for CSV/JSON outputs")
    analyse.add_argument("--figures", type=Path, default=None, help="folder for chart PNGs (optional)")
    analyse.add_argument("--holdout-days", type=int, default=90)

    rec = sub.add_parser("recommend", help="next-best products for a basket")
    data_args(rec)
    rec.add_argument("items", nargs="+", help='product names, e.g. "Glass Cafetiere 8 Cup"')
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = build_parser().parse_args(argv)
    if args.command == "generate":
        df = generate_orders(n_customers=args.customers, seed=args.seed)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(args.out, index=False)
        print(f"Wrote {len(df):,} order lines to {args.out}")
        return 0
    if args.command == "analyse":
        result = run_analysis(_load(args), holdout_days=args.holdout_days)
        print(format_console(result))
        paths = write_outputs(result, args.out, args.figures)
        print(f"\nWrote {len(paths)} files to {args.out}" + (f" and {args.figures}" if args.figures else ""))
        return 0
    sales, _, _ = clean_orders(_load(args))
    rules = association_rules(baskets(sales))
    suggestions = recommend(rules, set(args.items))
    if not suggestions:
        print("No significant rule matches this basket.")
        return 1
    for item in suggestions:
        print(item)
    return 0
