"""The full experiment: tune on dev, evaluate on held-out test, write metrics and charts."""

from __future__ import annotations

import json
from pathlib import Path

from .corpus import build_world
from .evaluate import by_group, make_systems, paired_bootstrap, run, summarise, tune_bm25
from .extraction import extract_all, extraction_scores
from .graph import FactTable
from .planner import plan
from .questions import build_questions
from .reader import read

LABELS = {"flat-bm25": "Flat BM25", "iterative-bm25": "Iterative BM25", "graph": "Graph"}


def experiment(seed: int = 2026, k: int = 5, per_kind: int = 12) -> dict:
    world = build_world(seed)
    questions = build_questions(world, per_kind=per_kind)
    dev = [q for q in questions if q.split == "dev"]
    test = [q for q in questions if q.split == "test"]
    dev_acc, k1, b = tune_bm25(world, dev, k)
    systems = make_systems(world, k1, b)
    outcomes = run(world, test, systems, k)
    dev_outcomes = run(world, dev, systems, k)
    sweep = {}
    for kk in (2, 3, 4, 5, 6, 8):
        s = summarise(run(world, test, systems, kk))
        sweep[kk] = {name: row["accuracy"] for name, row in s.items()}
    graph_table = FactTable.build(extract_all(world.passages), world.passages)
    programmes = [g.name for g in world.programmes.values()]
    graph_sys = next(s for s in systems if s.name == "graph")
    failures = []
    for o in outcomes:
        if o.system == "graph" and not o.correct:
            p = plan(o.question.text, programmes)
            a = read(p, graph_sys.retrieve(o.question.text, p, k).passages)
            failures.append(
                {
                    "question": o.question.text,
                    "expected": o.question.answer,
                    "got": "REFUSE" if a.refused else a.text,
                    "plan": " → ".join(p.path),
                    "reason": a.reason or "wrong answer",
                }
            )
    return {
        "seed": seed,
        "k": k,
        "corpus": {
            "passages": len(world.passages),
            "modules": len(world.modules),
            "staff": len(world.people),
            "programmes": len(world.programmes),
        },
        "questions": {"dev": len(dev), "test": len(test)},
        "extraction": extraction_scores(world),
        "graph": graph_table.stats(),
        "bm25_tuned": {"k1": k1, "b": b, "dev_accuracy_iterative": dev_acc},
        "dev": summarise(dev_outcomes),
        "test": summarise(outcomes),
        "test_by_hops": by_group(outcomes, lambda o: str(o.question.hops)),
        "test_by_wording": by_group(outcomes, lambda o: o.question.wording),
        "accuracy_vs_k": sweep,
        "graph_minus_iterative": paired_bootstrap(outcomes, "graph", "iterative-bm25"),
        "graph_minus_flat": paired_bootstrap(outcomes, "graph", "flat-bm25"),
        "graph_failures": failures,
    }


def write(results: dict, root: Path) -> None:
    (root / "reports").mkdir(exist_ok=True)
    (root / "docs").mkdir(exist_ok=True)
    (root / "reports" / "metrics.json").write_text(json.dumps(results, indent=2) + "\n")
    (root / "reports" / "results.md").write_text(markdown(results))
    charts(results, root / "docs")


def markdown(r: dict) -> str:
    cols = [
        "accuracy",
        "answerable_accuracy",
        "wrong_answer_rate",
        "false_refusal_rate",
        "refusal_recall",
        "full_support",
        "citation_precision",
        "p50_ms",
    ]
    lines = [
        f"# Results (seed {r['seed']}, k = {r['k']} passages)",
        "",
        f"Held-out test: {r['questions']['test']} questions about four departments "
        "never used for tuning.",
        "",
    ]
    lines.append("| System | " + " | ".join(c.replace("_", " ") for c in cols) + " |")
    lines.append("|---" * (len(cols) + 1) + "|")
    for name, row in r["test"].items():
        cells = [f"{row[c]:.2f}" if c == "p50_ms" else f"{row[c]:.1%}" for c in cols]
        lines.append(f"| {LABELS[name]} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Accuracy by passages needed",
        "",
        "| System | " + " | ".join(f"{h}" for h in r["test_by_hops"]["graph"]) + " |",
    ]
    lines.append("|---" * (len(r["test_by_hops"]["graph"]) + 1) + "|")
    for name, row in r["test_by_hops"].items():
        lines.append(f"| {LABELS[name]} | " + " | ".join(f"{v:.0%}" for v in row.values()) + " |")
    lines += [
        "",
        "## Accuracy by wording",
        "",
        "| System | dev wording | paraphrase (held out) |",
        "|---|---|---|",
    ]
    for name, row in r["test_by_wording"].items():
        lines.append(
            f"| {LABELS[name]} | {row.get('dev', 0):.0%} | {row.get('paraphrase', 0):.0%} |"
        )
    d, lo, hi = r["graph_minus_iterative"]
    d2, lo2, hi2 = r["graph_minus_flat"]
    lines += [
        "",
        f"Graph minus iterative BM25: {d:+.1%} (95% CI {lo:+.1%} to {hi:+.1%}).",
        f"Graph minus flat BM25: {d2:+.1%} (95% CI {lo2:+.1%} to {hi2:+.1%}).",
        "",
    ]
    lines += [
        "## Every graph failure on the test split",
        "",
        "| Question | Expected | Got | Plan | Why |",
        "|---|---|---|---|---|",
    ]
    for f in r["graph_failures"]:
        lines.append(
            f"| {f['question']} | {f['expected']} | {f['got']} | {f['plan']} | {f['reason']} |"
        )
    return "\n".join(lines) + "\n"


def charts(r: dict, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colours = {"flat-bm25": "#8c8c8c", "iterative-bm25": "#3b7dd8", "graph": "#d9822b"}
    fig, ax = plt.subplots(figsize=(7, 4))
    hops = list(r["test_by_hops"]["graph"].keys())
    width = 0.26
    for i, (name, row) in enumerate(r["test_by_hops"].items()):
        ax.bar(
            [j + (i - 1) * width for j in range(len(hops))],
            [row[h] for h in hops],
            width,
            label=LABELS[name],
            color=colours[name],
        )
    ax.set_xticks(range(len(hops)), [f"{h} passage{'s' if h != '1' else ''}" for h in hops])
    ax.set_ylabel("Accuracy on held-out test")
    ax.set_ylim(0, 1.05)
    ax.set_title("Accuracy by how many passages the answer needs")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "accuracy_by_hops.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    ks = sorted(int(k) for k in r["accuracy_vs_k"])
    for name in LABELS:
        ax.plot(
            ks,
            [r["accuracy_vs_k"][k][name] for k in ks],
            marker="o",
            label=LABELS[name],
            color=colours[name],
        )
    ax.set_xlabel("Passages given to the reader (k)")
    ax.set_ylabel("Accuracy on held-out test")
    ax.set_ylim(0, 1.05)
    ax.set_title("A bigger budget does not rescue flat retrieval")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "accuracy_vs_k.png", dpi=130)
    plt.close(fig)
