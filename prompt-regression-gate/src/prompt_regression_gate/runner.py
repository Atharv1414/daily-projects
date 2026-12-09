"""Run one prompt version over every case, several samples each, and check every answer."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from .cassette import Cassette, cassette_key
from .checks import parse_output, run_checks
from .domain import Case, RunResult, Sample
from .errors import LLMError, RunFileError
from .llm import LLMClient, call_with_retry, cost_usd
from .prompts import Prompt, render_user

log = logging.getLogger("prompt_gate.runner")


def run_one(
    client: LLMClient,
    prompt: Prompt,
    case: Case,
    sample: int,
    cassette: Cassette | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Sample:
    user = render_user(case)
    key = cassette_key(client.model, prompt.sha, case.message, sample)
    cached = cassette.get(key) if cassette else None
    started = time.perf_counter()
    if cached:
        raw, tin, tout, meta = cached["raw"], cached["in"], cached["out"], cached.get("meta", {})
        meta = {**meta, "replayed": True}
    else:
        try:
            resp = call_with_retry(
                lambda: client.complete(
                    prompt.text, [{"role": "user", "content": user}], sample=sample
                ),
                sleep=sleep,
            )
        except LLMError as exc:
            # A failed call is a failed sample, not a crashed run: it shows up in the report.
            log.warning("case %s sample %d failed: %s", case.id, sample, exc)
            checks = run_checks(case, None, f"model call failed: {exc}")
            return Sample(case.id, sample, "", None, f"model call failed: {exc}", checks)
        raw, tin, tout, meta = resp.text, resp.input_tokens, resp.output_tokens, resp.meta
        if cassette is not None:
            cassette.put(
                key,
                {
                    "case": case.id,
                    "sample": sample,
                    "raw": raw,
                    "in": tin,
                    "out": tout,
                    "meta": meta,
                },
            )
    latency = (time.perf_counter() - started) * 1000
    output, error = parse_output(raw)
    return Sample(
        case_id=case.id,
        sample=sample,
        raw=raw,
        output=output,
        parse_error=error,
        checks=run_checks(case, output, error),
        latency_ms=round(latency, 2),
        input_tokens=tin,
        output_tokens=tout,
        cost_usd=cost_usd(client.model, tin, tout),
        meta=meta,
    )


def run_suite(
    client: LLMClient,
    prompt: Prompt,
    cases: Sequence[Case],
    samples: int = 3,
    workers: int = 4,
    cassette: Cassette | None = None,
    mode: str = "demo",
    sleep: Callable[[float], None] = time.sleep,
) -> RunResult:
    if samples < 1:
        raise ValueError("samples must be at least 1")
    jobs = [(case, s) for case in cases for s in range(samples)]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(
            pool.map(lambda job: run_one(client, prompt, job[0], job[1], cassette, sleep), jobs)
        )
    results.sort(key=lambda s: (s.case_id, s.sample))
    log.info("ran %s: %d samples over %d cases", prompt.name, len(results), len(cases))
    return RunResult(
        prompt_name=prompt.name,
        prompt_sha=prompt.sha,
        model=client.model,
        samples_per_case=samples,
        samples=results,
        created=datetime.now(UTC).isoformat(timespec="seconds"),
        mode=mode,
    )


def save_run(run: RunResult, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run.to_dict(), indent=1), encoding="utf-8")


def load_run(path: Path) -> RunResult:
    try:
        return RunResult.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError as exc:
        raise RunFileError(f"no run file at {path}") from exc
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise RunFileError(f"{path} is not a saved run: {exc}") from exc
