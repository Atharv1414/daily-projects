"""The agent loop, written out: ask the model, run the tools it asks for, feed the results
back, stop on a final answer or when the step budget runs out."""

from __future__ import annotations

import json
from typing import Any

from .errors import BudgetExceeded, ToolInputError, ToolNotAllowed
from .llm import LLMClient
from .tools import ROLE_TOOLS, TOOLS, RunContext, run_tool
from .tracing import Timer, Tracer


def run_agent(
    llm: LLMClient,
    tracer: Tracer,
    ctx: RunContext,
    role: str,
    system: str,
    user_content: str,
    max_steps: int,
) -> str:
    messages: list[dict[str, Any]] = [{"role": "user", "content": user_content}]
    tools = [TOOLS[name].schema() for name in ROLE_TOOLS[role]]
    for step in range(1, max_steps + 1):
        with Timer() as t:
            resp = llm.complete(role, system, messages, tools)
        tracer.llm(role, step, resp, t.ms)
        messages.append({"role": "assistant", "content": resp.content})
        calls = resp.tool_calls()
        if resp.stop_reason != "tool_use" or not calls:
            return resp.text()
        results = []
        for call in calls:  # all results go back in one user message
            with Timer() as tt:
                try:
                    out = run_tool(ctx, role, call["name"], call.get("input") or {})
                    content, is_error = json.dumps(out, default=str), False
                except (ToolInputError, ToolNotAllowed) as exc:
                    content, is_error = json.dumps({"error": str(exc)}), True
            tracer.tool(role, step, call["name"], tt.ms, not is_error, content)
            block = {"type": "tool_result", "tool_use_id": call["id"], "content": content}
            if is_error:
                block["is_error"] = True
            results.append(block)
        messages.append({"role": "user", "content": results})
    raise BudgetExceeded(f"{role} did not finish within {max_steps} steps")
