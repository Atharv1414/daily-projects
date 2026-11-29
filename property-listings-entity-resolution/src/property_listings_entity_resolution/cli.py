"""Command line: pler generate | run | evaluate | demo."""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import time
from pathlib import Path

from . import warehouse
from .clustering import cluster
from .config import Settings
from .evaluate import exact_key_baseline, read_truth, score
from .generator import generate
from .pipeline import _load_model, run_all, run_day
from .report import field_weights, threshold_curve, weight_histogram


def _evaluate(con, feeds: Path, settings: Settings, docs: Path | None) -> dict:
    truth = read_truth(feeds / "truth.csv")
    listings = warehouse.current_listings(con)
    predicted = dict(
        con.execute("select listing_id, entity_id from entity_map where is_current").fetchall()
    )
    model_scores = score(predicted, truth)
    baseline = score(exact_key_baseline(listings), truth)

    edges = con.execute("select left_id, right_id, weight from match_edge").fetchall()
    curve = []
    for t in [settings.review_threshold + 0.5 * i for i in range(0, 25)]:
        clusters, _ = cluster(listings.keys(), [e for e in edges if e[2] >= t], listings)
        curve.append((t, score({m: str(i) for i, c in enumerate(clusters) for m in c}, truth)))
    if docs is not None:
        docs.mkdir(parents=True, exist_ok=True)
        weight_histogram(
            con, docs / "match_weights.png", settings.match_threshold, settings.review_threshold
        )
        model = _load_model(con)
        if model is not None:
            field_weights(model, docs / "field_weights.png")
        threshold_curve(curve, docs / "threshold_curve.png", settings.match_threshold)
    best = max(curve, key=lambda p: p[1].pairwise_f1)
    return {
        "model": model_scores.__dict__,
        "baseline_exact_key": baseline.__dict__,
        "best_threshold": best[0],
        "best_f1": best[1].pairwise_f1,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pler", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate", help="write synthetic feeds and truth.csv")
    g.add_argument("--properties", type=int, default=8_000)
    g.add_argument("--days", type=int, default=5)
    g.add_argument("--seed", type=int, default=7)
    r = sub.add_parser("run", help="process every day folder, or one with --day")
    r.add_argument("--day", type=int)
    r.add_argument("--refit", action="store_true", help="re-estimate the model on all pairs")
    sub.add_parser("evaluate", help="score against truth.csv and draw charts into docs/")
    d = sub.add_parser("demo", help="generate, run all days, rerun one day, evaluate")
    d.add_argument("--properties", type=int, default=8_000)
    d.add_argument(
        "--seed", type=int, default=2025, help="2025 is the held-out test seed; 7 was used to tune"
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    settings = Settings()

    if args.command == "generate":
        print(json.dumps(generate(settings.feeds_dir, args.properties, args.days, args.seed)))
        return 0

    if args.command == "demo":
        shutil.rmtree(settings.feeds_dir, ignore_errors=True)
        settings.warehouse.unlink(missing_ok=True)
        start = time.perf_counter()
        counts = generate(settings.feeds_dir, args.properties, seed=args.seed)
        print(
            f"generated {counts['properties']:,} properties as {counts['rows']:,} feed rows "
            "over 5 days "
            f"in {time.perf_counter() - start:.1f}s"
        )
    con = warehouse.connect(settings.warehouse)

    if args.command in ("run", "demo"):
        if args.command == "run" and args.day:
            stats = [run_day(con, settings.feeds_dir / f"day={args.day:02d}", settings, args.refit)]
        else:
            stats = run_all(con, settings.feeds_dir, settings)
        print(
            f"{'run':>4} {'files':>5} {'accepted':>8} {'quarantined':>11} {'new':>6} "
            f"{'changed':>7} "
            f"{'pairs':>8} {'matches':>7} {'review':>6} {'entities':>8} {'merges':>6} {'secs':>5}"
        )
        for s in stats:
            print(
                f"{s.run_id:>4} {s.files_loaded:>5} {s.accepted:>8} {s.rejected:>11} "
                f"{s.new_listings:>6} "
                f"{s.changed_listings:>7} {s.candidate_pairs:>8} {s.matches:>7} {s.reviews:>6} "
                f"{s.entities:>8} {s.merges:>6} {sum(s.seconds.values()):>5.1f}"
            )
        if args.command == "demo":
            again = run_day(con, settings.feeds_dir / "day=05", settings)
            print(
                f"rerun of day=05: {again.files_loaded} files loaded, {again.files_skipped} "
                "skipped as already seen, "
                f"{again.new_listings} new listings, {again.entities} entities (unchanged)"
            )

    if args.command in ("evaluate", "demo"):
        result = _evaluate(con, settings.feeds_dir, settings, Path("docs"))
        m, b = result["model"], result["baseline_exact_key"]
        print(f"\n{'':24}{'pairwise P':>11}{'pairwise R':>11}{'F1':>7}{'B3 F1':>7}{'entities':>9}")
        print(
            f"{'exact-key baseline':24}"
            f"{b['pairwise_precision']:>11.3f}{b['pairwise_recall']:>11.3f}"
            f"{b['pairwise_f1']:>7.3f}{b['bcubed_f1']:>7.3f}{b['predicted_entities']:>9,}"
        )
        print(
            f"{'Fellegi-Sunter + EM':24}"
            f"{m['pairwise_precision']:>11.3f}{m['pairwise_recall']:>11.3f}"
            f"{m['pairwise_f1']:>7.3f}{m['bcubed_f1']:>7.3f}{m['predicted_entities']:>9,}"
        )
        print(f"{'true properties':24}{'':>36}{m['true_entities']:>9,}")
        print(
            f"best threshold on this data: {result['best_threshold']:.1f} (F1 "
            f"{result['best_f1']:.3f}); "
            f"configured: {settings.match_threshold:.1f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
