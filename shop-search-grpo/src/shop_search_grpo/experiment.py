"""The whole study: train every way, score on held-out searches, save the numbers and one model."""

from __future__ import annotations

import copy
import json
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import torch

from .batches import generate, pad_prompts, rows
from .catalogue import Catalogue, build_catalogue
from .evaluate import Scores, by_group, paired_gap, read_programs, score_filters
from .network import Shape, TinyGPT
from .reinforce import Feedback, GrpoSettings, train_grpo, train_keep_best
from .rewards import Judge, outcomes, recall, strict
from .rules import rule_filter
from .searches import Search, draw_searches
from .serve import WEIGHTS, SearchService
from .supervised import learn_examples, read_the_log
from .tokens import Vocabulary

Example = tuple[list[int], list[int]]


@dataclass(frozen=True)
class Plan:
    """Sizes for one run of the study. Learning from outcomes always gets 204,800 tries."""

    labels: int = 400
    log: int = 8000
    tests: int = 3000
    checks: int = 1000  # used for choosing settings, never for reporting
    looseness: float = 0.35
    noise: float = 0.1
    seeds: tuple[int, ...] = (0, 1, 2)
    read_steps: int = 600
    label_steps: int = 500
    keep: GrpoSettings = GrpoSettings(steps=800)
    grpo: GrpoSettings = GrpoSettings(steps=400, tries=16, lr=1e-3, temperature=1.4)
    hybrid_keep: GrpoSettings = GrpoSettings(steps=400)
    hybrid_grpo: GrpoSettings = GrpoSettings(steps=400, lr=1e-3)


class Data:
    """Everything drawn once. Test searches are kept out of the log and the labels."""

    def __init__(self, plan: Plan) -> None:
        self.shop: Catalogue = build_catalogue()
        self.judge = Judge(self.shop, strict)
        self.tests = draw_searches(plan.tests, 1, self.shop, plan.looseness)
        taken = {s.text for s in self.tests}
        self.checks = draw_searches(plan.checks, 2, self.shop, plan.looseness, taken)
        taken |= {s.text for s in self.checks}
        self.labelled = draw_searches(plan.labels, 3, self.shop, 0.0, taken)
        self.log = draw_searches(plan.log, 4, self.shop, plan.looseness, taken)
        self.words = Vocabulary.from_log(s.text for s in self.log)
        self.examples = self.as_examples(self.labelled)

    def as_examples(self, searches: list[Search]) -> list[Example]:
        w = self.words
        return [(w.prompt(s.text), w.program(s.meant.to_tokens())) for s in searches]

    def feedback(self, noise: float, seed: int) -> list[Feedback]:
        happy = outcomes([s.meant for s in self.log], self.judge, noise, seed)
        return [
            Feedback(self.words.prompt(s.text), w) for s, w in zip(self.log, happy, strict=True)
        ]

    def score(self, model: TinyGPT, searches: list[Search]) -> Scores:
        prompts = pad_prompts([self.words.prompt(s.text) for s in searches])
        programs = rows(generate(model, prompts, self.words.index["<end>"]))
        answers = read_programs([self.words.decode(p) for p in programs])
        return score_filters(answers, searches, self.judge)


def starting_model(data: Data, plan: Plan, seed: int) -> TinyGPT:
    """Reads the log, then learns the labelled examples. Every other method starts here."""
    torch.manual_seed(seed)
    model = TinyGPT(Shape(len(data.words)))
    read_the_log(model, [data.words.prompt(s.text) for s in data.log], plan.read_steps, seed)
    learn_examples(model, data.examples, plan.label_steps, seed)
    return model


def train(
    method: str, start: TinyGPT, data: Data, plan: Plan, feedback: list[Feedback], seed: int
) -> TinyGPT:
    model = copy.deepcopy(start)
    words, judge, examples = data.words, data.judge, data.examples
    if method == "labels, longer":
        learn_examples(model, examples, 1600, seed + 50)
    elif method == "keep what worked":
        train_keep_best(model, feedback, examples, words, judge, plan.keep, seed)
    elif method == "GRPO":
        train_grpo(model, feedback, examples, words, judge, plan.grpo, seed)
    elif method == "keep, then GRPO":
        train_keep_best(model, feedback, examples, words, judge, plan.hybrid_keep, seed)
        train_grpo(model, feedback, examples, words, judge, plan.hybrid_grpo, seed + 1)
    elif method == "every search labelled":
        learn_examples(model, data.as_examples(data.log), 1600, seed + 50)
    elif method != "labels only":
        raise ValueError(f"unknown method {method!r}")
    return model


METHODS = (
    "labels only",
    "labels, longer",
    "GRPO",
    "keep what worked",
    "keep, then GRPO",
    "every search labelled",
)


def run_study(plan: Plan, out: Path, weights: Path = WEIGHTS, log=print) -> dict:
    data = Data(plan)
    rules = score_filters([rule_filter(s.text) for s in data.tests], data.tests, data.judge)
    scores: dict[str, list[Scores]] = {m: [] for m in METHODS}
    checks: dict[str, list[float]] = {m: [] for m in METHODS}
    seconds: dict[str, list[float]] = {m: [] for m in METHODS}
    first: dict[str, TinyGPT] = {}
    for seed in plan.seeds:
        began = time.perf_counter()
        start = starting_model(data, plan, seed)
        log(f"seed {seed}: starting model in {time.perf_counter() - began:.0f} s")
        feedback = data.feedback(plan.noise, seed)
        for method in METHODS:
            began = time.perf_counter()
            model = train(method, start, data, plan, feedback, seed)
            seconds[method].append(time.perf_counter() - began)
            scores[method].append(data.score(model, data.tests))
            checks[method].append(data.score(model, data.checks).summary()["exact"])
            if seed == plan.seeds[0]:
                first[method] = model
            log(f"  {method:<22} {scores[method][-1].exact.mean():.3f} {seconds[method][-1]:.0f} s")

    result: dict = {
        "plan": asdict(plan),
        "sizes": {"words": len(data.words), "parameters": _count(first["GRPO"])},
        "loose_share": float(np.mean([s.loose for s in data.tests])),
        "methods": {"phrase book": _row([rules], data.tests, [0.0])},
    }
    for method in METHODS:
        result["methods"][method] = _row(scores[method], data.tests, seconds[method])
    exact = {m: [s.exact for s in scores[m]] for m in METHODS}
    result["gaps"] = {
        f"{a} minus {b}": paired_gap(exact[a], exact[b])
        for a, b in (
            ("GRPO", "labels, longer"),
            ("keep what worked", "GRPO"),
            ("keep, then GRPO", "keep what worked"),
        )
    }
    result["noise"] = _noise(plan, data, first["labels only"], log)
    result["bad_reward"] = _bad_reward(plan, data, first["labels only"], log)

    # The model to ship is chosen on the check searches, and so is how sure it has to be.
    outcome_methods = ("GRPO", "keep what worked", "keep, then GRPO")
    shipped = max(outcome_methods, key=lambda m: float(np.mean(checks[m])))
    weights.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(weights, names=np.array(data.words.names), **first[shipped].to_arrays())
    result["shipped"] = {"method": shipped} | _serving(data, weights)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def _count(model: TinyGPT) -> int:
    return sum(p.numel() for p in model.parameters())


def _row(scores: list[Scores], tests: list[Search], seconds: list[float]) -> dict:
    summaries = [s.summary() for s in scores]
    groups = [by_group(s, tests) for s in scores]
    return {
        **{k: float(np.mean([s[k] for s in summaries])) for k in summaries[0]},
        "exact_by_seed": [s["exact"] for s in summaries],
        "groups": {k: float(np.mean([g[k] for g in groups])) for k in groups[0]},
        "seconds": float(np.mean(seconds)),
    }


def _noise(plan: Plan, data: Data, start: TinyGPT, log) -> dict:
    """The same training when more of the shoppers leave with something else."""
    table: dict = {}
    for noise in (0.0, 0.3, 0.5):
        feedback = data.feedback(noise, 0)
        table[str(noise)] = {}
        for method in ("GRPO", "keep what worked"):
            model = train(method, start, data, plan, feedback, 0)
            table[str(noise)][method] = data.score(model, data.tests).summary()["exact"]
        log(f"noise {noise}: {table[str(noise)]}")
    return table


def _bad_reward(plan: Plan, data: Data, start: TinyGPT, log) -> dict:
    """GRPO rewarded for including the right products, with no penalty for extra ones."""
    model = copy.deepcopy(start)
    settings = replace(plan.grpo, rehearse=0.0)
    judge = Judge(data.shop, recall)
    rewards = train_grpo(
        model, data.feedback(plan.noise, 0), data.examples, data.words, judge, settings, 0
    )
    after = data.score(model, data.tests).summary()
    before = data.score(start, data.tests).summary()
    log(f"bad reward: {after}")
    ends = [float(np.mean(rewards[:20])), float(np.mean(rewards[-20:]))]
    return {"before": before, "after": after, "reward": ends}


def _serving(data: Data, weights: Path) -> dict:
    """Picks the confidence below which the phrase book takes over, then reports it on the tests."""
    service = SearchService.load(data.shop, weights)
    free = SearchService.load(data.shop, weights, typed_numbers_only=False)

    def judge_all(
        searches: list[Search], who: SearchService = service
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        sure, model_right, rules_right = [], [], []
        for s in searches:
            program, confidence = who.write(s.text)
            wanted = data.judge.results(s.meant)
            answers = [*read_programs([program]), rule_filter(s.text)]
            right = [
                a is not None and np.array_equal(data.judge.results(a), wanted) for a in answers
            ]
            sure.append(confidence)
            model_right.append(right[0])
            rules_right.append(right[1])
        return np.array(sure), np.array(model_right), np.array(rules_right)

    sure, model, rules = judge_all(data.checks)
    limits = np.round(np.arange(0, 1.0, 0.05), 2)
    threshold = float(max(limits, key=lambda t: np.where(sure >= t, model, rules).mean()))
    unlimited = judge_all(data.tests, free)[1]
    sure, model, rules = judge_all(data.tests)
    began = time.perf_counter()
    for s in data.tests[:300]:
        service.search(s.text)
    edges = [0, 0.5, 0.8, 0.95, 1.01]
    bands = [
        {
            "from": low,
            "to": min(high, 1.0),
            "share": float(((sure >= low) & (sure < high)).mean()),
            "right": float(model[(sure >= low) & (sure < high)].mean()),
        }
        for low, high in zip(edges, edges[1:], strict=False)
    ]
    return {
        "threshold": threshold,
        "model_alone": float(unlimited.mean()),
        "typed_numbers_only": float(model.mean()),
        "with_rules": float(np.where(sure >= threshold, model, rules).mean()),
        "to_rules": float((sure < threshold).mean()),
        "milliseconds": (time.perf_counter() - began) / 300 * 1000,
        "confidence": bands,
    }
