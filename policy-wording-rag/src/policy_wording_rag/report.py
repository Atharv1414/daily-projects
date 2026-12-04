"""Writes the evaluation as JSON, a Markdown table and two charts."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLUMNS = (
    ("value_accuracy", "Right value"),
    ("accuracy_when_answered", "Right when it answers"),
    ("citations_ok", "Citation checks pass"),
    ("undated_correct", "No-date handled"),
    ("out_of_scope_refused", "Off-topic refused"),
    ("before_cover_refused", "Pre-2023 refused"),
    ("false_refusals", "False refusals"),
)


def markdown_table(results: list[dict], split: str) -> str:
    rows = [r for r in results if r["split"] == split]
    head = "| System | " + " | ".join(label for _, label in COLUMNS) + " | Hit@1 | Hit@5 |"
    rule = "|---" * (len(COLUMNS) + 3) + "|"
    body = [
        f"| {r['system']} | "
        + " | ".join(f"{r[key]:.0%}" for key, _ in COLUMNS)
        + f" | {r['hit_at_1']:.0%} | {r['hit_at_5']:.0%} |"
        for r in rows
    ]
    return "\n".join([head, rule, *body])


def charts(results: list[dict], out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    systems = list(dict.fromkeys(r["system"] for r in results))
    paths = []

    fig, ax = plt.subplots(figsize=(9, 4.2))
    width = 0.38
    for i, split in enumerate(("dev", "test")):
        vals = [
            next(r["value_accuracy"] for r in results if r["system"] == s and r["split"] == split)
            for s in systems
        ]
        bars = ax.barh(
            [y + (i - 0.5) * width for y in range(len(systems))],
            vals,
            width,
            color=("#9db4c0", "#1f4e79")[i],
            label=f"{split} ({'tuned on' if split == 'dev' else 'unseen lay wording'})",
        )
        ax.bar_label(bars, labels=[f"{v:.0%}" for v in vals], padding=3, fontsize=8)
    ax.set_yticks(range(len(systems)), systems, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.08)
    ax.set_xlabel("Dated questions answered with the right edition's value")
    ax.set_title("Point-in-time retrieval vs naive RAG", loc="left", fontsize=11)
    ax.legend(loc="upper center", bbox_to_anchor=(0.4, -0.16), ncol=2, fontsize=8, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    p = out / "value_accuracy.png"
    fig.savefig(p, dpi=130)
    plt.close(fig)
    paths.append(p)

    full = [r for r in results if r["system"] == systems[-1]]
    fig, ax = plt.subplots(figsize=(9, 3.6))
    keys = [k for k, _ in COLUMNS]
    labels = [label for _, label in COLUMNS]
    for i, r in enumerate(full):
        bars = ax.bar(
            [x + (i - 0.5) * 0.38 for x in range(len(keys))],
            [r[k] for k in keys],
            0.38,
            color=("#9db4c0", "#1f4e79")[i],
            label=r["split"],
        )
        ax.bar_label(bars, labels=[f"{r[k]:.0%}" for k in keys], padding=2, fontsize=7)
    ax.set_xticks(range(len(keys)), labels, fontsize=8, rotation=12)
    ax.set_ylim(0, 1.12)
    ax.set_title(f"{systems[-1]}: dev vs test", loc="left", fontsize=11)
    ax.legend(fontsize=8, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    p = out / "full_system_dev_vs_test.png"
    fig.savefig(p, dpi=130)
    plt.close(fig)
    paths.append(p)
    return paths


def write(report: dict, reports: Path, docs: Path) -> list[Path]:
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    md = [
        f"# Evaluation (seed {report['seed']}, {report['questions']} questions, "
        f"refusal threshold {report['threshold']})",
        "",
    ]
    for split in ("dev", "test"):
        md += [f"## {split}", "", markdown_table(report["results"], split), ""]
    (reports / "evaluation.md").write_text("\n".join(md), encoding="utf-8")
    return [reports / "metrics.json", reports / "evaluation.md", *charts(report["results"], docs)]
