"""Markdown reports: the gate verdict for a pull request, and the two study write-ups."""

from __future__ import annotations

from collections import Counter

from .domain import RunResult
from .experiment import GATES, AgreementResult, BenchmarkResult
from .gate import GateReport


def _pct(x: float) -> str:
    return f"{x:.0%}"


def gate_markdown(report: GateReport, base: RunResult, cand: RunResult, top: int = 8) -> str:
    icon = "✅" if report.passed else "❌"
    m, lo, hi = report.score_delta
    lines = [
        f"# {icon} Prompt gate: {report.verdict}",
        "",
        f"Baseline **{report.baseline}** (`{base.prompt_sha}`) vs candidate **{report.candidate}** "
        f"(`{cand.prompt_sha}`), model `{cand.model}`, {cand.samples_per_case} samples per case, "
        f"{len(report.case_deltas)} cases, mode: {cand.mode}.",
        "",
        "| | Baseline | Candidate |",
        "|---|---:|---:|",
        f"| Samples passing | {_pct(report.pass_rates[0])} | {_pct(report.pass_rates[1])} |",
        f"| Cases passing every sample (pass^k) | {_pct(report.reliable_rates[0])} | "
        f"{_pct(report.reliable_rates[1])} |",
        f"| Cost of the run (USD) | {report.cost[0]:.4f} | {report.cost[1]:.4f} |",
        "",
        f"Mean score change: **{m:+.3f}** (95% CI {lo:+.3f} to {hi:+.3f}).",
        "",
        "## Rules",
        "",
        "| Rule | Result | Summary |",
        "|---|---|---|",
    ]
    for f in report.findings:
        lines.append(f"| `{f.rule}` | {'pass' if f.passed else '**FAIL**'} | {f.summary} |")
    failing = [f for f in report.findings if not f.passed and f.details]
    if failing:
        lines += ["", "## Why it failed", ""]
        for f in failing:
            lines.append(f"**{f.rule}**")
            lines += [f"- {d}" for d in f.details[:top]]
            if len(f.details) > top:
                lines.append(f"- ... and {len(f.details) - top} more")
            lines.append("")
    flagged_or_big = [
        s for s in report.slices if s["flagged"] or abs(s["base"] - s["cand"]) >= 0.05
    ]
    if flagged_or_big:
        lines += [
            "## Groups that moved",
            "",
            "| Group | Cases | Baseline | Candidate | Flagged |",
            "|---|---:|---:|---:|---|",
        ]
        for s in flagged_or_big:
            lines.append(
                f"| {s['slice']} | {s['cases']} | {_pct(s['base'])} | {_pct(s['cand'])} "
                f"| {'yes' if s['flagged'] else ''} |"
            )
        lines.append("")
    worst = sorted(report.case_deltas.items(), key=lambda kv: kv[1])[:5]
    lines += [
        "## Biggest drops",
        "",
        "| Case | Score change | Failing checks in candidate |",
        "|---|---:|---|",
    ]
    by_case = cand.by_case()
    for cid, d in worst:
        if d >= 0:
            break
        fails = Counter(c.name for s in by_case[cid] for c in s.checks if not c.passed)
        lines.append(
            f"| {cid} | {d:+.2f} | " + ", ".join(f"{n} ×{k}" for n, k in fails.most_common()) + " |"
        )
    if report.improvements:
        lines += ["", f"Improved (fail -> pass): {', '.join(report.improvements)}"]
    return "\n".join(lines) + "\n"


def benchmark_markdown(result: BenchmarkResult) -> str:
    n_reg = sum(c["regressed"] for c in result.candidates)
    n_ben = len(result.candidates) - n_reg
    lines = [
        "# Planted-regression benchmark",
        "",
        f"{n_ben} harmless prompt changes and {n_reg} changes with one planted regression, "
        "each run on the 72 golden cases with the offline simulator. A good gate catches the "
        "regressions and lets the harmless changes through.",
        "",
        "| Gate | Regressions caught | False alarms on harmless changes |",
        "|---|---:|---:|",
    ]
    for r in result.rates.values():
        (tl, th), (fl, fh) = r["tpr_ci"], r["fpr_ci"]
        lines.append(
            f"| {r['label']} | {r['caught']}/{n_reg} ({_pct(r['tpr'])}, CI {_pct(tl)}-{_pct(th)}) "
            f"| {r['alarms']}/{n_ben} ({_pct(r['fpr'])}, CI {_pct(fl)}-{_pct(fh)}) |"
        )
    lines += [
        "",
        "## Caught, by kind of regression",
        "",
        "| Regression | " + " | ".join(GATES) + " |",
        "|---|" + "---:|" * len(GATES),
    ]
    for kind, per_gate in sorted(result.by_kind.items()):
        cells = [f"{sum(v)}/{len(v)}" for v in (per_gate[g] for g in GATES)]
        lines.append(f"| {kind} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def agreement_markdown(result: AgreementResult) -> str:
    lines = [
        "# Judge agreement",
        "",
        f"{result.n} answers (from good and bad prompt versions) with adjudicated reference "
        f"ratings from 1 to 5. Label counts: "
        + ", ".join(f"{k}: {v}" for k, v in result.label_counts.items())
        + f". Agreement between the two raters (quadratic kappa): {result.rater_kappa:.2f}.",
        "",
        "| Judge | Quadratic kappa | Spearman | Exact | Within 1 | Bad answers caught (≤2) "
        "| Unscored |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, r in result.judges.items():
        lines.append(
            f"| {name} | {r['kappa']:.2f} | {r['spearman']:.2f} | {_pct(r['exact'])} | "
            f"{_pct(r['within_1'])} | {_pct(r['bad_recall'])} | {int(r['unscored'])} |"
        )
    if "llm_rubric" not in result.judges:
        lines += [
            "",
            "The LLM rubric judge needs `ANTHROPIC_API_KEY`; run "
            "`prompt-gate agreement --live` to add its row.",
        ]
    return "\n".join(lines) + "\n"
