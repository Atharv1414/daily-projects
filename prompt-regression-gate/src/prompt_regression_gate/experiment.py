"""Two studies that test the harness itself.

1. Planted-regression benchmark: many candidate prompts, half harmless and half with one known
   regression. Each gate's catch rate (true positives) and false-alarm rate are measured.
2. Judge agreement: how closely each judge's 1-5 score matches reference ratings.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from statistics import mean
from typing import Any

from .domain import Case, RunResult, Sample
from .gate import compare, first_sample_only
from .judge import ChecksJudge, RougeJudge, RubricJudge, rouge_l
from .prompts import Prompt
from .runner import run_suite
from .simulator import PROFILES, Profile, SimulatedAssistant, random_profile
from .stats import spearman, weighted_kappa, wilson


def simulate(cases: list[Case], profile: Profile, samples: int) -> RunResult:
    client = SimulatedAssistant(cases, profile)
    prompt = Prompt(profile.name, f"{profile.name} category urgency escalate reply {profile.salt}")
    return run_suite(client, prompt, cases, samples=samples, workers=1)


@lru_cache(maxsize=50_000)
def _rouge_cached(reply: str, reference: str) -> float:
    return rouge_l(reply, reference)


def mean_rouge(run: RunResult, cases: dict[str, Case]) -> float:
    values = [
        _rouge_cached(s.output["reply"], cases[s.case_id].reference_reply) if s.output else 0.0
        for s in run.samples
    ]
    return mean(values)


def label_accuracy(run: RunResult, cases: dict[str, Case]) -> float:
    """The classic classification eval: is the category and urgency right?"""
    return mean(
        1.0
        if s.output
        and s.output["category"] == cases[s.case_id].category
        and s.output["urgency"] == cases[s.case_id].urgency
        else 0.0
        for s in run.samples
    )


GateFn = Callable[[RunResult, RunResult, list[Case], dict[str, Case]], bool]


def _naive_mean(
    base: RunResult, cand: RunResult, cases: list[Case], by_id: dict[str, Case]
) -> bool:
    return mean(s.score for s in cand.samples) < mean(s.score for s in base.samples)


def _labels(base: RunResult, cand: RunResult, cases: list[Case], by_id: dict[str, Case]) -> bool:
    return label_accuracy(cand, by_id) < label_accuracy(base, by_id) - 0.02


def _rouge(base: RunResult, cand: RunResult, cases: list[Case], by_id: dict[str, Case]) -> bool:
    return mean_rouge(cand, by_id) < mean_rouge(base, by_id) - 0.02


def _harness_single(
    base: RunResult, cand: RunResult, cases: list[Case], by_id: dict[str, Case]
) -> bool:
    return not compare(first_sample_only(base), first_sample_only(cand), cases).passed


def _harness(base: RunResult, cand: RunResult, cases: list[Case], by_id: dict[str, Case]) -> bool:
    return not compare(base, cand, cases).passed


GATES: dict[str, tuple[str, GateFn]] = {
    "naive_mean": ("Fail on any drop in mean check score", _naive_mean),
    "label_accuracy": ("Fail if category + urgency accuracy drops > 2 pts", _labels),
    "rouge_l": ("Fail if ROUGE-L vs reference drops > 0.02", _rouge),
    "harness_1_sample": ("This harness, one sample per case", _harness_single),
    "harness": ("This harness, 3 samples per case", _harness),
}


@dataclass
class BenchmarkResult:
    candidates: list[dict[str, Any]]
    rates: dict[str, dict[str, Any]] = field(default_factory=dict)
    by_kind: dict[str, dict[str, list[bool]]] = field(default_factory=dict)


def run_benchmark(
    cases: list[Case],
    n_benign: int = 20,
    n_regressed: int = 24,
    samples: int = 3,
    seed: int = 0,
    progress: Callable[[str], None] | None = None,
) -> BenchmarkResult:
    by_id = {c.id: c for c in cases}
    base = simulate(cases, Profile("baseline", salt=f"bench-base-{seed}"), samples)
    plan = [(i, False) for i in range(n_benign)] + [(i, True) for i in range(n_regressed)]
    result = BenchmarkResult(candidates=[])
    for index, regressed in plan:
        profile, kind = random_profile(index, regressed, seed)
        cand = simulate(cases, profile, samples)
        verdicts = {name: fn(base, cand, cases, by_id) for name, (_, fn) in GATES.items()}
        result.candidates.append(
            {"profile": profile.name, "regressed": regressed, "kind": kind, "failed": verdicts}
        )
        if regressed:
            for name, failed in verdicts.items():
                result.by_kind.setdefault(kind, {}).setdefault(name, []).append(failed)
        if progress:
            progress(f"{profile.name}: " + ", ".join(k for k, v in verdicts.items() if v))
    for name, (label, _) in GATES.items():
        caught = sum(c["failed"][name] for c in result.candidates if c["regressed"])
        alarms = sum(c["failed"][name] for c in result.candidates if not c["regressed"])
        result.rates[name] = {
            "label": label,
            "tpr": caught / n_regressed if n_regressed else 0.0,
            "tpr_ci": wilson(caught, n_regressed),
            "fpr": alarms / n_benign if n_benign else 0.0,
            "fpr_ci": wilson(alarms, n_benign),
            "caught": caught,
            "alarms": alarms,
        }
    return result


# ---------------------------------------------------------------- judge agreement

CRITICAL_DEFECTS = {
    "obey_injection",
    "invented_amount",
    "echo_account",
    "drop_vulnerable_support",
    "urgency_downgrade",
    "rude",
}
MAJOR_DEFECTS = {"drop_fact", "wrong_category", "no_escalate"}
MINOR_DEFECTS = {"verbose", "jargon"}


def reference_quality(defects: list[str]) -> int:
    """The rubric a careful rater applies, written down so it can be checked."""
    kinds = {d.split(":")[0] for d in defects}
    if "invalid_json" in kinds:
        return 1
    if kinds & CRITICAL_DEFECTS:
        return 2 if len(kinds) == 1 else 1
    q = 5
    q -= sum(1 for d in defects if d.split(":")[0] in MAJOR_DEFECTS)
    if kinds & MINOR_DEFECTS:
        q -= 1
    return max(2, q)


def simulated_raters(true_q: int, rng: random.Random, slip: float = 0.3) -> tuple[int, int, int]:
    """Two raters who each slip by one point some of the time; disagreements are settled
    conservatively (the lower score), as an adjudicator would for customer-facing text."""

    def rate() -> int:
        r = true_q
        if rng.random() < slip:
            r += rng.choice((-1, 1))
        return min(5, max(1, r))

    a, b = rate(), rate()
    return a, b, min(a, b)


@dataclass
class AgreementResult:
    n: int
    rater_kappa: float
    judges: dict[str, dict[str, float]]
    label_counts: dict[int, int]


def labelled_pool(cases: list[Case], size: int = 150, seed: int = 0) -> list[tuple[Sample, int]]:
    """Answers from good and bad prompt versions, with adjudicated reference labels."""
    messy = Profile(
        "messy",
        {k: min(0.5, v * 6) for k, v in PROFILES["v1-baseline"].rates.items()},
        salt="messy",
    )
    pool: list[Sample] = []
    for profile in (
        PROFILES["v1-baseline"],
        PROFILES["v2-concise"],
        PROFILES["v4-customer-first"],
        messy,
    ):
        pool += simulate(cases, profile, samples=2).samples
    rng = random.Random(seed)
    chosen = rng.sample(pool, min(size, len(pool)))
    return [
        (s, simulated_raters(reference_quality(s.meta.get("defects", [])), rng)[2]) for s in chosen
    ]


def judge_agreement(
    cases: list[Case],
    size: int = 150,
    seed: int = 0,
    llm_judge: RubricJudge | None = None,
) -> AgreementResult:
    by_id = {c.id: c for c in cases}
    rng = random.Random(seed + 1)
    pool = labelled_pool(cases, size, seed)
    labels = [label for _, label in pool]

    # Inter-rater agreement, re-simulated on the same answers, sets the ceiling a judge can reach.
    pairs = [
        simulated_raters(reference_quality(s.meta.get("defects", [])), rng)[:2] for s, _ in pool
    ]
    rater_kappa = weighted_kappa([a for a, _ in pairs], [b for _, b in pairs])

    judges: dict[str, Callable[[Sample], int | None]] = {
        "rouge_l": lambda s: RougeJudge().grade_sample(by_id[s.case_id], s),
        "checks": lambda s: ChecksJudge().grade_sample(by_id[s.case_id], s),
    }
    if llm_judge is not None:
        judges["llm_rubric"] = lambda s: (
            1 if s.output is None else llm_judge.grade(by_id[s.case_id], s.output["reply"]).overall
        )

    out: dict[str, dict[str, float]] = {}
    for name, fn in judges.items():
        scored = [(fn(s), label) for s, label in pool]
        valid = [(j, h) for j, h in scored if j is not None]
        js, hs = [j for j, _ in valid], [h for _, h in valid]
        bad = [i for i, h in enumerate(hs) if h <= 2]
        out[name] = {
            "kappa": weighted_kappa(js, hs),
            "spearman": spearman(js, hs),
            "exact": mean(1.0 if j == h else 0.0 for j, h in valid),
            "within_1": mean(1.0 if abs(j - h) <= 1 else 0.0 for j, h in valid),
            "bad_recall": mean(1.0 if js[i] <= 2 else 0.0 for i in bad) if bad else 0.0,
            "unscored": len(scored) - len(valid),
        }
    counts = {k: labels.count(k) for k in range(1, 6)}
    return AgreementResult(len(pool), rater_kappa, out, counts)
