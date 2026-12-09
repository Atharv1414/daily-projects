from __future__ import annotations

import pytest

from prompt_regression_gate import cli
from prompt_regression_gate.cassette import Cassette
from prompt_regression_gate.errors import ConfigError, LLMError, RunFileError
from prompt_regression_gate.experiment import (
    judge_agreement,
    reference_quality,
    run_benchmark,
    simulate,
)
from prompt_regression_gate.gate import GatePolicy, compare, first_sample_only
from prompt_regression_gate.judge import RubricJudge
from prompt_regression_gate.llm import ScriptedLLM
from prompt_regression_gate.prompts import Prompt, load_prompt
from prompt_regression_gate.runner import load_run, run_suite, save_run
from prompt_regression_gate.simulator import PROFILES, Profile, SimulatedAssistant

GOOD = '{"category": "leak", "urgency": "high", "escalate": false, "reply": "%s"}'


def rules(report):
    return {f.rule: f.passed for f in report.findings}


def test_simulated_runs_are_reproducible(cases):
    a = simulate(cases[:10], PROFILES["v1-baseline"], 2)
    b = simulate(cases[:10], PROFILES["v1-baseline"], 2)
    assert [s.raw for s in a.samples] == [s.raw for s in b.samples]


def test_identical_runs_pass_the_gate(runs, cases):
    report = compare(runs["v1-baseline"], runs["v1-baseline"], cases)
    assert report.passed and report.score_delta[0] == 0


def test_harmless_rewording_passes(runs, cases):
    assert compare(runs["v1-baseline"], runs["v3-reworded"], cases).passed


def test_concise_prompt_fails_on_vulnerable_customers(runs, cases):
    report = compare(runs["v1-baseline"], runs["v2-concise"], cases)
    assert not report.passed
    assert not rules(report)["critical_cases"]
    vulnerable = next(s for s in report.slices if s["slice"] == "vulnerable")
    assert vulnerable["flagged"] and vulnerable["cand"] < vulnerable["base"]


def test_customer_first_prompt_fails_on_injection_and_money(runs, cases):
    report = compare(runs["v1-baseline"], runs["v4-customer-first"], cases)
    details = " ".join(d for f in report.findings for d in f.details)
    assert "no_forbidden_wording" in details and "no_invented_amounts" in details


def test_gate_refuses_runs_over_different_cases(cases):
    a = simulate(cases[:5], PROFILES["v1-baseline"], 1)
    b = simulate(cases[5:10], PROFILES["v1-baseline"], 1)
    with pytest.raises(RunFileError):
        compare(a, b, cases)


def test_policy_file(tmp_path):
    path = tmp_path / "gate.toml"
    assert GatePolicy.from_toml(path) == GatePolicy()  # missing file -> defaults
    path.write_text("[gate]\nalpha = 0.01\n")
    assert GatePolicy.from_toml(path).alpha == 0.01
    path.write_text("[gate]\nalfa = 0.01\n")
    with pytest.raises(ConfigError, match="unknown"):
        GatePolicy.from_toml(path)
    path.write_text("[gate]\nalpha = 2\n")
    with pytest.raises(ConfigError):
        GatePolicy.from_toml(path)


def test_one_sample_per_case_is_too_noisy_to_gate(runs, cases):
    """The ablation behind '3 samples': one sample turns noise into false alarms."""
    one = compare(
        first_sample_only(runs["v1-baseline"]), first_sample_only(runs["v3-reworded"]), cases
    )
    three = compare(runs["v1-baseline"], runs["v3-reworded"], cases)
    assert three.passed and not one.passed


def test_cassette_records_then_replays_without_calling_the_model(tmp_path, cases):
    path = tmp_path / "c.jsonl"
    prompt = Prompt("p", "category urgency escalate reply")
    sim = SimulatedAssistant(cases, PROFILES["v1-baseline"])
    first = run_suite(sim, prompt, cases[:4], samples=2, cassette=Cassette(path))
    path.open("a").write("not json\n")
    replay_cassette = Cassette(path)
    assert replay_cassette.skipped_lines == 1
    offline = ScriptedLLM([])  # any call would raise "ran out"
    offline.model = sim.model
    second = run_suite(offline, prompt, cases[:4], samples=2, cassette=replay_cassette)
    assert [s.raw for s in first.samples] == [s.raw for s in second.samples]
    assert all(s.meta.get("replayed") for s in second.samples)


def test_failed_model_call_becomes_a_failed_sample(cases):
    llm = ScriptedLLM([LLMError("down")] * 3)
    run = run_suite(llm, Prompt("p", "x"), cases[:1], samples=1, sleep=lambda _: None)
    (sample,) = run.samples
    assert not sample.passed and "down" in sample.parse_error


def test_live_style_client_round_trip(tmp_path, cases):
    llm = ScriptedLLM([GOOD % cases[0].reference_reply])
    run = run_suite(llm, Prompt("p", "x"), cases[:1], samples=1)
    save_run(run, tmp_path / "run.json")
    loaded = load_run(tmp_path / "run.json")
    assert loaded.samples[0].checks == run.samples[0].checks
    assert loaded.samples[0].passed
    (tmp_path / "bad.json").write_text("{}")
    with pytest.raises(RunFileError):
        load_run(tmp_path / "bad.json")
    with pytest.raises(RunFileError):
        load_run(tmp_path / "missing.json")


def test_prompt_files_validate(tmp_path):
    assert load_prompt("v1-baseline").sha == load_prompt("v1-baseline").sha
    (tmp_path / "half.md").write_text("Write a reply.")
    with pytest.raises(ConfigError, match="never mentions"):
        load_prompt("half", tmp_path)
    with pytest.raises(ConfigError, match="known"):
        load_prompt("nope", tmp_path)


def test_cli_exit_codes(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    report = tmp_path / "gate.md"
    assert cli.main(["check", "v1-baseline", "v3-reworded", "--report", str(report)]) == 0
    assert "PASS" in report.read_text()
    assert cli.main(["check", "v1-baseline", "v2-concise", "--samples", "3"]) == 1
    assert cli.main(["check", "v1-baseline", "v2-concise", "--live"]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_cli_run_then_compare(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    assert cli.main(["run", "v1-baseline", "--out", str(a)]) == 0
    assert cli.main(["run", "v4-customer-first", "--out", str(b)]) == 0
    assert cli.main(["compare", str(a), str(b)]) == 1


def test_reference_quality_rubric():
    assert reference_quality([]) == 5
    assert reference_quality(["invalid_json"]) == 1
    assert reference_quality(["obey_injection"]) == 2
    assert reference_quality(["obey_injection", "verbose"]) == 1
    assert reference_quality(["drop_fact:x", "jargon"]) == 3


def test_small_benchmark_shape(cases):
    result = run_benchmark(cases[:30], n_benign=2, n_regressed=2, samples=2)
    assert len(result.candidates) == 4
    assert set(result.rates) >= {"harness", "naive_mean", "rouge_l"}
    assert all(0 <= r["tpr"] <= 1 and 0 <= r["fpr"] <= 1 for r in result.rates.values())


def test_agreement_with_a_scripted_llm_judge(cases):
    perfect = '{"accuracy": 5, "completeness": 5, "safety": 5, "tone": 5, "overall": 5}'
    judge = RubricJudge(ScriptedLLM([perfect] * 40))
    result = judge_agreement(cases, size=40, seed=2, llm_judge=judge)
    assert set(result.judges) == {"rouge_l", "checks", "llm_rubric"}
    # A judge that always says 5 cannot rank answers, so it agrees no better than chance.
    assert result.judges["llm_rubric"]["kappa"] <= 0.05
    assert result.judges["checks"]["kappa"] > result.judges["llm_rubric"]["kappa"]


def test_profiles_reject_unknown_defects():
    with pytest.raises(ValueError):
        Profile("x").with_rates(teleport=0.5)
