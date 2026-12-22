"""fedreadmit: train, compare, attack."""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DataConfig, ExperimentConfig
from .data import make_network
from .evaluation import auroc_difference
from .experiments import (
    EPSILONS,
    FEDERATED,
    attack_seeds,
    gains_by_size,
    run_seeds,
    summarise,
    train_everything,
)
from .features import FEATURE_NAMES, to_labels, to_matrix
from .federated import Site, train_federated, train_private
from .model import Network
from .privacy import noise_for

REPORTED_SEEDS = tuple(range(101, 109))
"""Seeds 1 to 4 were used for tuning and appear in no result."""


def _config(args: argparse.Namespace) -> ExperimentConfig:
    return ExperimentConfig(data=DataConfig(seed=args.seed, scale=args.scale))


def compare(args: argparse.Namespace) -> None:
    results = run_seeds(_config(args), REPORTED_SEEDS[: args.seeds], args.workers)
    summary, gains = summarise(results), gains_by_size(results)
    print(f"{args.seeds} simulated networks. Every trust counts equally.\n")
    for member, title in ((True, "12 trusts that trained"), (False, "2 trusts that did not")):
        print(title)
        print(f"  {'method':<22}{'AUROC':>8}{'sd':>8}{'capture':>9}{'cal.':>7}{'cal. adj.':>11}")
        for row in summary[summary["member"] == member].itertuples():
            tail = (
                f"{row.calibration_error:>7.3f}{row.calibration_error_adjusted:>11.3f}"
                if np.isfinite(row.calibration_error)
                else f"{'-':>7}{'-':>11}"
            )
            line = f"  {row.method:<22}{row.auroc:>8.3f}{row.auroc_sd:>8.3f}{row.capture:>9.1%}"
            print(line + tail)
        print()
    print("What joining is worth, smallest trust first")
    print(f"  {'trust':<14}{'patients':>9}{'alone':>8}{'federated':>11}{'gain':>8}  better in")
    for row in gains.itertuples():
        line = f"  {row.trust:<14}{row.trained_on:>9,}{row.alone:>8.3f}{row.federated:>11.3f}"
        print(f"{line}{row.gain:>+8.3f}  {row.seeds_better} of {args.seeds}")
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        summary.round(5).to_csv(out / "summary.csv", index=False)
        gains.round(5).to_csv(out / "gains.csv", index=False)


def attack(args: argparse.Namespace) -> None:
    report = attack_seeds(_config(args), REPORTED_SEEDS[: args.seeds], args.workers)
    print("Rebuilding a patient's record from what a trust sends (1.0 is a perfect copy)")
    print(f"  bare gradient of one patient       {report.exact:.3f}")
    print(f"    and whether they were readmitted {report.outcomes_read:.0%} right")
    print(f"  the same, under secure aggregation {report.masked:.3f}")
    print(f"  the same, with the privacy noise   {report.noisy:.3f}")
    print("\nGuessing who was in the smallest trust's training data (0.5 is chance)")
    print(f"  {'model':<24}{'AUC':>7}{'caught at 1% false alarms':>27}")
    for row in report.membership.itertuples():
        print(f"  {row.model:<24}{row.auc:>7.3f}{row.caught_at_1_percent:>27.1%}")


def secure(args: argparse.Namespace) -> None:
    config = _config(args)
    network = make_network(config.data)
    sites = [Site.from_trust(trust) for trust in network.members]
    model = Network(len(FEATURE_NAMES), config.model.hidden)
    start = model.initial(config.model)
    plan = replace(config.federated, rounds=args.rounds, participation=0.85)
    outcomes = {}
    for name, protected in (("plain", False), ("secure", True)):
        begin = time.perf_counter()
        result = train_federated(
            sites, model, start, replace(plan, secure=protected), config.data.seed
        )
        outcomes[name] = result
        print(
            f"{name:<7}{time.perf_counter() - begin:6.2f} s  "
            f"{result.bytes_per_trust / 1024:7.0f} KB sent by each trust  "
            f"{result.skipped} of {args.rounds} rounds skipped"
        )
    same = np.array_equal(outcomes["plain"].params, outcomes["secure"].params)
    print(f"Identical models, bit for bit: {'yes' if same else 'NO'}")
    private = {
        flag: train_private(
            sites, model, start, replace(config.privacy, steps=args.rounds), 1, 0.85, flag
        ).params
        for flag in (False, True)
    }
    same = np.array_equal(private[False], private[True])
    print(f"And with differential privacy:  {'yes' if same else 'NO'}")


def privacy(args: argparse.Namespace) -> None:
    plan = ExperimentConfig().privacy
    print(f"{plan.steps} steps, {plan.sampling_rate:.0%} of patients in each, delta {plan.delta}")
    for epsilon in EPSILONS:
        noise = noise_for(epsilon, plan.delta, plan.sampling_rate, plan.steps)
        print(f"  epsilon {epsilon:<4g} needs noise of {noise:6.2f} x the clipping length")


def figures(args: argparse.Namespace) -> None:
    from . import figures as draw
    from .attacks import reconstruct_patient
    from .secure_aggregation import decode, encode, secure_sum

    out, results = Path(args.out), Path(args.results)
    out.mkdir(parents=True, exist_ok=True)
    summary = pd.read_csv(results / "summary.csv")
    draw.methods_chart(summary, out / "methods.png")
    draw.gains_chart(pd.read_csv(results / "gains.csv"), out / "gains.png")
    draw.privacy_chart(summary, out / "privacy.png")

    config = _config(args)
    site = Site.from_trust(make_network(config.data).members[-1])
    model = Network(len(FEATURE_NAMES), config.model.hidden)
    # The attack needs hidden units that are awake, so train briefly first.
    params = site.local_update(
        model, model.initial(config.model), config.federated, np.random.default_rng(0)
    )
    gradient = model.patient_gradients(params, site.x[:1], site.y[:1])[0]
    vectors = {i: encode(np.zeros(model.size), 5) for i in range(5)} | {0: encode(gradient, 5)}
    _, transcript = secure_sum(vectors, threshold=3)
    plan = config.privacy
    noise = noise_for(plan.epsilon, plan.delta, plan.sampling_rate, plan.steps) * plan.clip
    noisy = gradient + np.random.default_rng(1).normal(0, noise, model.size)
    draw.reconstruction_chart(
        site.x[0],
        {
            "Bare gradient": reconstruct_patient(model, gradient).record,
            "Secure aggregation": reconstruct_patient(model, decode(transcript.uploads[0])).record,
            "Privacy noise": reconstruct_patient(model, noisy).record,
        },
        out / "reconstruction.png",
    )
    print(f"Wrote 4 charts to {out}")


def check(args: argparse.Namespace) -> None:
    """One network in detail: is federated really as good as pooled?"""
    config = _config(args)
    trained = train_everything(config, (config.privacy.epsilon,))
    x = np.vstack([to_matrix(t.test) for t in trained.network.members])
    y = np.concatenate([to_labels(t.test) for t in trained.network.members])
    scores = {
        FEDERATED: trained.model.logits(trained.federated.params, x),
        "pooled": trained.model.logits(trained.pooled, x),
        "private": trained.model.logits(trained.private[config.privacy.epsilon].params, x),
        "alone": np.concatenate(
            [
                trained.model.logits(trained.alone[t.name], to_matrix(t.test))
                for t in trained.network.members
            ]
        ),
    }
    found = {}
    for other in ("pooled", "private", "alone"):
        gap = auroc_difference(y, scores[FEDERATED], scores[other])
        found[f"federated minus {other}"] = [round(v, 4) for v in (gap.estimate, gap.low, gap.high)]
    print(json.dumps({"test_patients": len(y), "auroc_gap_with_95_ci": found}, indent=2))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fedreadmit", description=__doc__)
    parser.add_argument("--seed", type=int, default=REPORTED_SEEDS[0])
    parser.add_argument("--scale", type=float, default=1.0, help="size of every trust")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("compare", help="every method over several networks")
    command.add_argument("--seeds", type=int, default=8, choices=range(2, 9), metavar="2-8")
    command.add_argument("--workers", type=int, default=4)
    command.add_argument("--out", help="folder for CSV results")
    command.set_defaults(run=compare)
    commands.add_parser("check", help="gaps with intervals").set_defaults(run=check)
    command = commands.add_parser("attack", help="try to break the privacy")
    command.add_argument("--seeds", type=int, default=8, choices=range(1, 9), metavar="1-8")
    command.add_argument("--workers", type=int, default=4)
    command.set_defaults(run=attack)
    command = commands.add_parser("secure", help="train through secure aggregation")
    command.add_argument("--rounds", type=int, default=20)
    command.set_defaults(run=secure)
    commands.add_parser("privacy", help="noise needed for each epsilon").set_defaults(run=privacy)
    command = commands.add_parser("figures", help="draw the charts")
    command.add_argument("--results", default="reports")
    command.add_argument("--out", default="docs")
    command.set_defaults(run=figures)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.ERROR)
    try:
        args.run(args)
    except (ValueError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
