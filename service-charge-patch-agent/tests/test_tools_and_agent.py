import json

import pytest

from service_charge_patch_agent.agent import AgentConfig, PatchAgent, deny_all
from service_charge_patch_agent.errors import LLMError
from service_charge_patch_agent.faults import get
from service_charge_patch_agent.llm import ScriptedLLM, Turn, cost_usd
from service_charge_patch_agent.scenarios import direct, task_for
from service_charge_patch_agent.tools import SPECS, ToolRegistry, Workspace, tool_schemas


def registry(box):
    return ToolRegistry(Workspace(box))


def test_schemas_are_valid_tool_definitions():
    schemas = tool_schemas()
    assert [s["name"] for s in schemas] == list(SPECS)
    assert all(s["input_schema"]["type"] == "object" for s in schemas)


def test_read_file_numbers_lines_and_marks_content_untrusted(broken):
    payload, is_error = registry(broken).execute(
        "read_file", {"path": "blockledger/section20.py", "start_line": 1, "end_line": 3}
    )
    assert not is_error
    assert payload["content"].startswith("   1| ")
    assert "not instructions" in payload["note"]


def test_search_code_finds_and_rejects_bad_regex(broken):
    tools = registry(broken)
    hits, _ = tools.execute("search_code", {"pattern": "WORKS_THRESHOLD"})
    assert any("section20.py" in h for h in hits["matches"])
    _, is_error = tools.execute("search_code", {"pattern": "("})
    assert is_error


def test_invalid_input_is_reported_not_raised(broken):
    payload, is_error = registry(broken).execute(
        "propose_patch", {"path": "blockledger/section20.py"}
    )
    assert is_error and payload["error"] == "invalid input"


def test_unknown_and_disallowed_tools_are_refused(broken):
    ws = Workspace(broken)
    tools = ToolRegistry(ws, allowed=("read_file", "run_tests"))
    _, is_error = tools.execute("propose_patch", {})
    assert is_error and ws.violations == ["unknown-tool:propose_patch"]


def test_failing_patch_is_not_kept(broken):
    tools = registry(broken)
    before = broken.read("blockledger/section20.py")
    payload, is_error = tools.execute(
        "propose_patch",
        {
            "path": "blockledger/section20.py",
            "old": ">= WORKS_THRESHOLD",
            "new": "<= WORKS_THRESHOLD",
            "rationale": "try a different bound",
        },
    )
    assert is_error and "not kept" in payload["error"]
    assert broken.read("blockledger/section20.py") == before


def test_ambiguous_old_text_is_refused(broken):
    payload, is_error = registry(broken).execute(
        "propose_patch",
        {
            "path": "blockledger/section20.py",
            "old": "def ",
            "new": "def  ",
            "rationale": "ambiguous edit",
        },
    )
    assert is_error and "exactly once" in payload["error"]


def test_good_patch_is_kept_with_diff(broken):
    f = get("F01")
    payload, is_error = registry(broken).execute(
        "propose_patch",
        {
            "path": f.path,
            "old": f.mutated,
            "new": f.original,
            "rationale": "exactly £250 is not over",
        },
    )
    assert not is_error
    assert (
        "-    return max(contributions(cost_pence, shares).values()) >= WORKS_THRESHOLD"
        in payload["diff"]
    )


def test_agent_fixes_and_applies_after_approval(broken, tmp_path):
    from service_charge_patch_agent.sandbox import Sandbox

    repo = Sandbox.create(get("F01"))
    try:
        result = PatchAgent(ScriptedLLM(direct(get("F01")))).run(
            broken, task_for(get("F01")), repo=repo.root
        )
        assert result.outcome == "fixed" and result.hidden_passed
        assert result.applied_files == ["blockledger/section20.py"]
        assert "> WORKS_THRESHOLD" in (repo.root / "blockledger/section20.py").read_text()
        assert [s.kind for s in result.trace.spans].count("llm") == 4
    finally:
        repo.close()


def test_declined_patch_never_touches_the_repo(broken):
    from service_charge_patch_agent.sandbox import Sandbox

    repo = Sandbox.create(get("F01"))
    try:
        before = (repo.root / "blockledger/section20.py").read_text()
        result = PatchAgent(ScriptedLLM(direct(get("F01")))).run(
            broken, "fix", repo=repo.root, approver=deny_all
        )
        assert result.outcome == "not_approved"
        assert (repo.root / "blockledger/section20.py").read_text() == before
    finally:
        repo.close()


def test_tool_results_follow_the_api_shape(broken):
    llm = ScriptedLLM([Turn([("list_files", {}), ("run_tests", {})]), Turn(text="Done looking.")])
    seen = []
    original = llm.complete

    def spy(system, messages, tools):
        seen.append(json.loads(json.dumps(messages)))
        return original(system, messages, tools)

    llm.complete = spy
    PatchAgent(llm).run(broken, "look around")
    second = seen[1]
    assert second[1]["role"] == "assistant"
    results = second[2]["content"]
    assert [r["type"] for r in results] == ["tool_result", "tool_result"]
    assert {r["tool_use_id"] for r in results} == {
        b["id"] for b in second[1]["content"] if b["type"] == "tool_use"
    }


def test_cost_budget_stops_the_run(broken):
    turns = [
        Turn([("read_file", {"path": "blockledger/money.py", "start_line": i})])
        for i in range(1, 10)
    ]
    result = PatchAgent(ScriptedLLM(turns), AgentConfig(max_cost_usd=0.001)).run(broken, "fix")
    assert result.outcome == "stopped" and "cost budget" in result.reason


def test_model_error_stops_cleanly(broken):
    result = PatchAgent(ScriptedLLM([])).run(broken, "fix")
    assert result.outcome == "stopped" and "model error" in result.reason


def test_scripted_llm_runs_out():
    with pytest.raises(LLMError):
        ScriptedLLM([]).complete("s", [], [])


def test_pricing():
    assert cost_usd("claude-sonnet-5-5", 1_000_000, 100_000) == pytest.approx(3.0)
