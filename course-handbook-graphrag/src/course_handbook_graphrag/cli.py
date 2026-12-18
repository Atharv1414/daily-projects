"""handbook-rag: ask the handbook, inspect the graph, or rerun the experiment."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .corpus import build_world
from .evaluate import make_systems
from .llm import ClaudeClient, phrase
from .planner import plan
from .reader import read
from .report import experiment, write


def ask(args: argparse.Namespace) -> int:
    world = build_world(args.seed)
    system = next(s for s in make_systems(world) if s.name == args.system)
    p = plan(args.question, [g.name for g in world.programmes.values()])
    r = system.retrieve(args.question, p, args.k)
    a = read(p, r.passages)
    print(f"plan: {p.kind} start={list(p.start)} path={' → '.join(p.path) or '-'}")
    print(f"retrieved ({system.name}, k={args.k}): {', '.join(r.ids)}")
    for note in r.notes:
        print(f"  retriever: {note}")
    for step in a.trace:
        print(f"  reader:    {step}")
    llm = None
    if args.live:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("ANTHROPIC_API_KEY is not set; answering without the model.")
        else:
            llm = ClaudeClient()
    text, problems = phrase(args.question, r.passages, a, llm)
    print(f"answer: {text}")
    for problem in problems:
        print(f"  model reply rejected: {problem}")
    return 0


def show_graph(args: argparse.Namespace) -> int:
    world = build_world(args.seed)
    graph = next(s for s in make_systems(world) if s.name == "graph").graph
    edges = graph.neighbours(args.entity)
    if not edges:
        print(f"No facts about {args.entity!r}.")
        return 1
    for relation, obj in edges:
        print(f"{args.entity} --{relation}--> {obj}")
    return 0


def export(args: argparse.Namespace) -> int:
    world = build_world(args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as fh:
        for p in world.passages:
            fh.write(
                json.dumps({"id": p.pid, "kind": p.kind, "heading": p.heading, "text": p.text})
                + "\n"
            )
    print(f"wrote {len(world.passages)} passages to {out}")
    return 0


def report(args: argparse.Namespace) -> int:
    results = experiment(args.seed, args.k)
    write(results, Path(args.root))
    for name, row in results["test"].items():
        print(
            f"{name:<15} accuracy {row['accuracy']:.1%}  wrong {row['wrong_answer_rate']:.1%}  "
            f"refused-when-answerable {row['false_refusal_rate']:.1%}  "
            f"full support {row['full_support']:.1%}"
        )
    d, lo, hi = results["graph_minus_iterative"]
    print(f"graph - iterative: {d:+.1%} (95% CI {lo:+.1%} to {hi:+.1%})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="handbook-rag", description=__doc__)
    parser.add_argument("--seed", type=int, default=2026)
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("ask", help="answer one question")
    a.add_argument("question")
    a.add_argument("--system", choices=["flat-bm25", "iterative-bm25", "graph"], default="graph")
    a.add_argument("--k", type=int, default=5)
    a.add_argument(
        "--live",
        action="store_true",
        help="phrase the answer with Claude (needs ANTHROPIC_API_KEY)",
    )
    a.set_defaults(func=ask)
    g = sub.add_parser("graph", help="show the facts about one entity")
    g.add_argument("entity")
    g.set_defaults(func=show_graph)
    e = sub.add_parser("export", help="write the handbook passages as JSON lines")
    e.add_argument("--out", default="data/handbook.jsonl")
    e.set_defaults(func=export)
    r = sub.add_parser(
        "report", help="tune on dev, evaluate on test, write reports/ and docs/ charts"
    )
    r.add_argument("--k", type=int, default=5)
    r.add_argument("--root", default=".")
    r.set_defaults(func=report)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
