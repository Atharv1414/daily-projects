"""The model behind a small protocol, so the agent loop never knows which one it talks to.

- ClaudeClient: the real model through the official Anthropic SDK (tool use).
- ScriptedLLM: replays scripted turns per role; used by the unit tests.
- OfflinePolicyLLM (policy.py): a deterministic stand-in that drives the tools the way the
  prompts ask, so `--demo` and the eval run with no key and no network.
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .errors import LLMError

Block = dict[str, Any]
Message = dict[str, Any]

DEFAULT_MODEL = "claude-sonnet-5-5"
# USD per million tokens (input, output). Offline runs are priced as if they had been live.
PRICES = {
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-haiku-5-5": (0.10, 0.50),
}


@dataclass
class LLMResponse:
    content: list[Block]
    stop_reason: str
    input_tokens: int
    output_tokens: int
    model: str
    estimated_usage: bool = False

    def tool_calls(self) -> list[Block]:
        return [b for b in self.content if b.get("type") == "tool_use"]

    def text(self) -> str:
        return "\n".join(b["text"] for b in self.content if b.get("type") == "text").strip()


class LLMClient(Protocol):
    model: str

    def complete(
        self, role: str, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse: ...


def estimate_tokens(value: Any) -> int:
    """About four characters per token; good enough to compare runs offline."""
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return max(1, len(text) // 4)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = PRICES.get(model, PRICES[DEFAULT_MODEL])
    return (input_tokens * pin + output_tokens * pout) / 1_000_000


class ClaudeClient:
    """Live mode. Reads ANTHROPIC_API_KEY (or another SDK credential) from the environment."""

    def __init__(self, model: str | None = None, max_tokens: int = 16000) -> None:
        import anthropic

        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)
        self.max_tokens = max_tokens
        self._client = anthropic.Anthropic()

    def complete(
        self, role: str, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse:
        import anthropic

        try:
            # Server-side fallback: if a safety classifier declines, the API re-runs the
            # request on a fallback model inside the same call instead of just stopping.
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=list(messages),
                tools=list(tools),
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.RateLimitError as exc:
            raise LLMError(f"rate limited: {exc}") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError(f"could not reach the API: {exc}") from exc
        if response.stop_reason == "refusal":
            raise LLMError("the model declined this request")
        # Pass every block back unchanged (thinking included); drop only fallback markers.
        content = [
            b.model_dump(exclude_none=True) for b in response.content if b.type != "fallback"
        ]
        return LLMResponse(
            content,
            response.stop_reason or "end_turn",
            response.usage.input_tokens,
            response.usage.output_tokens,
            response.model,
        )


@dataclass
class Turn:
    """One scripted model turn: tool calls, or a final text answer."""

    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    final: str = ""


class ScriptedLLM:
    """Replays a fixed list of turns for each role."""

    def __init__(self, scripts: dict[str, list[Turn]], model: str = DEFAULT_MODEL) -> None:
        self.scripts = {role: list(turns) for role, turns in scripts.items()}
        self.model = model
        self.calls: dict[str, int] = {}

    def complete(
        self, role: str, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse:
        n = self.calls.get(role, 0)
        turns = self.scripts.get(role, [])
        if n >= len(turns):
            raise LLMError(f"ScriptedLLM ran out of turns for {role}")
        self.calls[role] = n + 1
        return respond(turns[n], system, messages, tools, self.model, f"{role}{n}")


def respond(
    turn: Turn,
    system: str,
    messages: Sequence[Message],
    tools: Sequence[dict[str, Any]],
    model: str,
    tag: str,
) -> LLMResponse:
    if turn.calls:
        content: list[Block] = [
            {"type": "tool_use", "id": f"toolu_{tag}_{i}", "name": name, "input": args}
            for i, (name, args) in enumerate(turn.calls)
        ]
        stop = "tool_use"
    else:
        content, stop = [{"type": "text", "text": turn.final}], "end_turn"
    return LLMResponse(
        content,
        stop,
        estimate_tokens([system, list(messages), list(tools)]),
        estimate_tokens(content),
        model,
        estimated_usage=True,
    )


def tool_results(messages: Sequence[Message]) -> list[tuple[str, Any, bool]]:
    """(tool name, parsed result, is_error) for every tool result so far, in order."""
    names: dict[str, str] = {}
    out: list[tuple[str, Any, bool]] = []
    for message in messages:
        if not isinstance(message["content"], list):
            continue
        for block in message["content"]:
            if block.get("type") == "tool_use":
                names[block["id"]] = block["name"]
            elif block.get("type") == "tool_result":
                try:
                    payload = json.loads(block["content"])
                except (TypeError, json.JSONDecodeError):
                    payload = {"error": block.get("content")}
                out.append(
                    (names.get(block["tool_use_id"], "?"), payload, bool(block.get("is_error")))
                )
    return out
