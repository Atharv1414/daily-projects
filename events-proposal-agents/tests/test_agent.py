import json
from types import SimpleNamespace

import pytest

from events_proposal_agents.agent import run_agent
from events_proposal_agents.errors import BudgetExceeded, LLMError
from events_proposal_agents.llm import ClaudeClient, ScriptedLLM, Turn, cost_usd
from events_proposal_agents.orchestrator import EventsDesk
from events_proposal_agents.tracing import Tracer

SEARCH = {"attendees": 30, "layout": "classroom", "start_date": "2027-02-02", "days": 1}


def test_loop_runs_tools_and_returns_final_text(ctx):
    llm = ScriptedLLM(
        {
            "availability": [
                Turn([("search_function_rooms", SEARCH)]),
                Turn(final='{"chosen": null}'),
            ]
        }
    )
    tracer = Tracer()
    out = run_agent(llm, tracer, ctx, "availability", "sys", "{}", 4)
    assert out == '{"chosen": null}'
    assert [s.kind for s in tracer.spans] == ["llm", "tool", "llm"]
    assert ctx.evidence[0].tool == "search_function_rooms"


def test_tool_errors_go_back_to_the_model_not_up_the_stack(ctx):
    seen = []

    class Spy(ScriptedLLM):
        def complete(self, role, system, messages, tools):
            seen.append(messages[-1])
            return super().complete(role, system, messages, tools)

    llm = Spy(
        {
            "availability": [
                Turn([("quote_package", {}), ("search_function_rooms", {"attendees": -1})]),
                Turn(final="done"),
            ]
        }
    )
    run_agent(llm, Tracer(), ctx, "availability", "sys", "{}", 3)
    results = seen[1]["content"]
    assert len(results) == 2 and all(r["is_error"] for r in results)  # one message, both errors
    assert "may not call" in json.loads(results[0]["content"])["error"]


def test_step_budget_stops_runaway_agents(ctx):
    llm = ScriptedLLM({"availability": [Turn([("search_function_rooms", SEARCH)])] * 5})
    with pytest.raises(BudgetExceeded):
        run_agent(llm, Tracer(), ctx, "availability", "sys", "{}", 3)


def test_token_budget_is_enforced(ctx):
    llm = ScriptedLLM({"availability": [Turn(final="x")]})
    with pytest.raises(BudgetExceeded):
        run_agent(llm, Tracer(token_budget=5), ctx, "availability", "sys", "{}", 3)


def test_scripted_llm_runs_out_loudly():
    llm = ScriptedLLM({})
    with pytest.raises(LLMError):
        llm.complete("pricing", "", [], [])


def test_orchestrator_end_to_end_with_scripted_model():
    decline = {"status": "decline", "customer_message": "Thank you, but we are full that day."}
    llm = ScriptedLLM(
        {
            "orchestrator": [
                Turn([("read_enquiry", {})]),
                Turn([("submit_proposal", {"proposal": decline})]),
                Turn(final="sent"),
            ]
        }
    )
    result = EventsDesk(llm).handle("Room for 40 people on 3 March 2027 in Leeds")
    assert result.status == "decline" and result.review["approved"]
    assert result.final_text == "sent"


def test_llm_failure_escalates_instead_of_crashing():
    result = EventsDesk(ScriptedLLM({})).handle("anything")
    assert result.status == "escalated" and "ran out" in result.error


def test_cost_uses_the_model_price_table():
    assert cost_usd("claude-sonnet-5-5", 1_000_000, 100_000) == pytest.approx(3.0)


def test_claude_client_converts_blocks_and_passes_fallbacks(monkeypatch):
    calls = {}

    def fake_create(**kwargs):
        calls.update(kwargs)
        blocks = [
            SimpleNamespace(type="text", model_dump=lambda **_: {"type": "text", "text": "hi"}),
            SimpleNamespace(type="fallback", model_dump=lambda **_: {}),
        ]
        return SimpleNamespace(
            content=blocks,
            stop_reason="end_turn",
            model="claude-sonnet-5-5",
            usage=SimpleNamespace(input_tokens=10, output_tokens=2),
        )

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    monkeypatch.setenv("AGENT_MODEL", "claude-sonnet-5-5")
    client = ClaudeClient()
    client._client = SimpleNamespace(
        beta=SimpleNamespace(messages=SimpleNamespace(create=fake_create))
    )
    resp = client.complete("pricing", "sys", [{"role": "user", "content": "x"}], [])
    assert resp.text() == "hi" and len(resp.content) == 1
    assert calls["fallbacks"] == "default" and calls["model"] == "claude-sonnet-5-5"


def test_claude_client_raises_on_refusal(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    client = ClaudeClient()
    client._client = SimpleNamespace(
        beta=SimpleNamespace(
            messages=SimpleNamespace(
                create=lambda **_: SimpleNamespace(stop_reason="refusal", content=[])
            )
        )
    )
    with pytest.raises(LLMError, match="declined"):
        client.complete("pricing", "", [], [])
