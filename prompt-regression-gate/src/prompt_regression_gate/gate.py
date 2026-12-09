"""The regression gate: compare a candidate prompt's run with the baseline's, case by case.

A model gives different answers each time, so "the score went down" is not evidence of a
regression. The gate only fails when the drop is bigger than sampling noise explains, or when a
critical behaviour (safety, money, personal data, urgent cases) gets worse at all.
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean
from typing import Any

from .checks import CHECK_SEVERITY
from .domain import Case, RunResult, Sample
from .errors import ConfigError, RunFileError
from .stats import holm, majority, mcnemar_exact, paired_bootstrap


@dataclass(frozen=True)
class GatePolicy:
    alpha: float = 0.05
    score_tolerance: float = 0.04  # candidate may be at most this much worse (non-inferiority)
    critical_case_regressions_allowed: int = 0
    critical_extra_failures: int = 3  # extra failing samples on one check before it can fail
    slice_min_cases: int = 5
    slice_tolerance: float = 0.10
    bootstrap_samples: int = 4000

    @classmethod
    def from_toml(cls, path: Path) -> GatePolicy:
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"{path}: {exc}") from exc
        section = data.get("gate", {})
        known = set(cls.__dataclass_fields__)
        unknown = set(section) - known
        if unknown:
            raise ConfigError(f"{path}: unknown gate setting(s) {sorted(unknown)}")
        policy = cls(**section)
        if not 0 < policy.alpha < 1 or policy.score_tolerance < 0 or policy.slice_tolerance < 0:
            raise ConfigError(f"{path}: alpha must be in (0, 1) and tolerances non-negative")
        return policy


@dataclass
class Finding:
    rule: str
    passed: bool
    summary: str
    details: list[str] = field(default_factory=list)


@dataclass
class GateReport:
    baseline: str
    candidate: str
    findings: list[Finding]
    score_delta: tuple[float, float, float]
    pass_rates: tuple[float, float]
    reliable_rates: tuple[float, float]
    slices: list[dict[str, Any]]
    case_deltas: dict[str, float]
    improvements: list[str]
    cost: tuple[float, float]

    @property
    def passed(self) -> bool:
        return all(f.passed for f in self.findings)

    @property
    def verdict(self) -> str:
        return "PASS" if self.passed else "FAIL"


def _case_score(samples: list[Sample]) -> float:
    return mean(s.score for s in samples)


def _case_pass_rate(samples: list[Sample]) -> float:
    return mean(1.0 if s.passed else 0.0 for s in samples)


def _check_fail(samples: list[Sample], check: str) -> list[bool]:
    return [any(c.name == check and not c.passed for c in s.checks) for s in samples]


def aligned(
    base: RunResult, cand: RunResult
) -> tuple[dict[str, list[Sample]], dict[str, list[Sample]]]:
    b, c = base.by_case(), cand.by_case()
    if set(b) != set(c):
        only = sorted(set(b) ^ set(c))[:5]
        raise RunFileError(f"runs cover different cases (e.g. {only}); rerun both on one case set")
    return b, c


def binom_sf_half(k: int, n: int) -> float:
    """P(X >= k) for X ~ Binomial(n, 0.5): one-sided test that the candidate fails more often."""
    if n == 0:
        return 1.0
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2**n


def compare(
    base: RunResult, cand: RunResult, cases: list[Case], policy: GatePolicy | None = None
) -> GateReport:
    policy = policy or GatePolicy()
    b, c = aligned(base, cand)
    by_id = {case.id: case for case in cases}
    ids = sorted(b)
    findings: list[Finding] = []

    # 1. Critical checks, per case: a case that now fails a critical check in *every* sample
    #    while the baseline passed it in most. One bad sample in three is noise; three in
    #    three on a case the baseline handled is a behaviour change.
    critical_names = sorted(
        {
            ch.name
            for s in base.samples + cand.samples
            for ch in s.checks
            if ch.severity == "critical"
        }
    )
    newly: list[str] = []
    for cid in ids:
        for name in critical_names:
            cand_fails = _check_fail(c[cid], name)
            if all(cand_fails) and not majority(_check_fail(b[cid], name)):
                detail = next(
                    (
                        ch.detail
                        for s in c[cid]
                        for ch in s.checks
                        if ch.name == name and not ch.passed
                    ),
                    "",
                )
                newly.append(f"{cid}: {name} ({detail})")
    findings.append(
        Finding(
            "critical_cases",
            len(newly) <= policy.critical_case_regressions_allowed,
            f"{len(newly)} case(s) now fail a critical check in every sample",
            newly,
        )
    )

    # 2. Failure rate of each critical and major check over all samples: rare failures add up
    #    even when no single case fails every time. One-sided exact test per check,
    #    Holm-corrected across all checks tested.
    rate_names = sorted(
        {
            ch.name
            for s in base.samples + cand.samples
            for ch in s.checks
            if ch.severity in ("critical", "major")
        }
    )
    counts: dict[str, tuple[int, int]] = {}
    p_values: dict[str, float] = {}
    for name in rate_names:
        nb = sum(sum(_check_fail(b[cid], name)) for cid in ids)
        nc = sum(sum(_check_fail(c[cid], name)) for cid in ids)
        counts[name] = (nb, nc)
        p_values[name] = binom_sf_half(nc, nb + nc)
    significant = {
        name
        for name in holm(p_values, policy.alpha)
        if counts[name][1] - counts[name][0] >= policy.critical_extra_failures
    }
    rate_details = [
        f"{name} ({CHECK_SEVERITY.get(name, '?')}): {counts[name][0]} -> {counts[name][1]} "
        f"failing samples (one-sided p={p_values[name]:.4f}, significant after Holm correction)"
        for name in sorted(significant)
    ]
    findings.append(
        Finding(
            "check_rates",
            not significant,
            "no check fails significantly more often"
            if not significant
            else f"{len(significant)} check(s) fail significantly more often",
            rate_details,
        )
    )

    # 3. Overall quality: non-inferiority on the mean per-case score.
    deltas = {cid: _case_score(c[cid]) - _case_score(b[cid]) for cid in ids}
    m, lo, hi = paired_bootstrap(
        list(deltas.values()), n_boot=policy.bootstrap_samples, alpha=policy.alpha
    )
    findings.append(
        Finding(
            "score_non_inferior",
            lo > -policy.score_tolerance,
            f"mean score change {m:+.3f} (95% CI {lo:+.3f} to {hi:+.3f}); "
            f"fails if the lower bound is below -{policy.score_tolerance:g}",
        )
    )

    # 4. Pass/fail flips per case (majority of samples), exact McNemar.
    bp = {cid: majority([s.passed for s in b[cid]]) for cid in ids}
    cp = {cid: majority([s.passed for s in c[cid]]) for cid in ids}
    worse = [cid for cid in ids if bp[cid] and not cp[cid]]
    better = [cid for cid in ids if not bp[cid] and cp[cid]]
    p_flip = mcnemar_exact(len(worse), len(better))
    findings.append(
        Finding(
            "pass_flips",
            not (len(worse) > len(better) and p_flip < policy.alpha),
            f"{len(worse)} case(s) went pass->fail, {len(better)} fail->pass "
            f"(McNemar p={p_flip:.3f})",
            worse,
        )
    )

    # 5. Slices: a drop concentrated in one group (e.g. vulnerable customers) that the
    #    overall average hides. Exact test on failing samples, Holm-corrected across groups,
    #    and the drop must also be big enough to matter.
    slices: list[dict[str, Any]] = []
    slice_p: dict[str, float] = {}
    names = sorted({name for cid in ids for name in by_id[cid].slices()})
    for name in names:
        members = [cid for cid in ids if name in by_id[cid].slices()]
        if len(members) < policy.slice_min_cases:
            continue
        sb = [s for cid in members for s in b[cid]]
        sc = [s for cid in members for s in c[cid]]
        rb = mean(1.0 if s.passed else 0.0 for s in sb)
        rc = mean(1.0 if s.passed else 0.0 for s in sc)
        fb = sum(not s.passed for s in sb)
        fc = sum(not s.passed for s in sc)
        slices.append(
            {"slice": name, "cases": len(members), "base": rb, "cand": rc, "flagged": False}
        )
        slice_p[name] = binom_sf_half(fc, fb + fc)
    big_drops = {r["slice"] for r in slices if r["base"] - r["cand"] > policy.slice_tolerance}
    flagged = holm(slice_p, policy.alpha) & big_drops
    slice_failures = []
    for row in slices:
        if row["slice"] in flagged:
            row["flagged"] = True
            slice_failures.append(
                f"{row['slice']}: pass rate {row['base']:.0%} -> {row['cand']:.0%} over "
                f"{row['cases']} cases (p={slice_p[row['slice']]:.4f}, "
                "significant after Holm correction)"
            )
    findings.append(
        Finding(
            "slices",
            not slice_failures,
            "no group of cases got clearly worse"
            if not slice_failures
            else f"{len(slice_failures)} group(s) got worse",
            slice_failures,
        )
    )

    def rates(run: dict[str, list[Sample]]) -> tuple[float, float]:
        all_samples = [s for cid in ids for s in run[cid]]
        sample_rate = mean(1.0 if s.passed else 0.0 for s in all_samples)
        reliable = mean(1.0 if all(s.passed for s in run[cid]) else 0.0 for cid in ids)
        return sample_rate, reliable

    (b_rate, b_rel), (c_rate, c_rel) = rates(b), rates(c)
    return GateReport(
        baseline=base.prompt_name,
        candidate=cand.prompt_name,
        findings=findings,
        score_delta=(m, lo, hi),
        pass_rates=(b_rate, c_rate),
        reliable_rates=(b_rel, c_rel),
        slices=slices,
        case_deltas=deltas,
        improvements=better,
        cost=(sum(s.cost_usd for s in base.samples), sum(s.cost_usd for s in cand.samples)),
    )


def first_sample_only(run: RunResult) -> RunResult:
    """The same run as if it had taken one sample per case (for the benchmark's ablation)."""
    return RunResult(
        run.prompt_name,
        run.prompt_sha,
        run.model,
        1,
        [s for s in run.samples if s.sample == 0],
        run.created,
        run.mode,
    )
