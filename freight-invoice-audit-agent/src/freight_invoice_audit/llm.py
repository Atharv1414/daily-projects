"""Model abstraction: a small protocol, the real Claude client and a deterministic ScriptedLLM.

Responses carry content blocks as plain dicts in the Messages API shape (text / tool_use), so the
agent loop is the same whichever model is behind it. Tests use only scripted models.
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from freight_invoice_audit.errors import ConfigError, LLMError

Block = dict[str, Any]
Message = dict[str, Any]


@dataclass
class LLMResponse:
    content: list[Block]
    stop_reason: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    estimated_usage: bool = False

    @property
    def text(self) -> str:
        return "\n".join(b["text"] for b in self.content if b.get("type") == "text").strip()

    @property
    def tool_calls(self) -> list[Block]:
        return [b for b in self.content if b.get("type") == "tool_use"]


class LLMClient(Protocol):
    model: str

    def complete(
        self, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse: ...


class ClaudeClient:
    """Calls Claude through the official SDK. Reads ANTHROPIC_API_KEY from the environment only."""

    def __init__(self, model: str, max_tokens: int = 8_000) -> None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise ConfigError("ANTHROPIC_API_KEY is not set. Use --demo to run offline.")
        import anthropic  # imported lazily so tests and demo mode never need the SDK client

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(max_retries=3)
        self.model = model
        self.max_tokens = max_tokens

    def complete(
        self, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse:
        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=list(messages),
                tools=list(tools),
            )
        except self._anthropic.APIStatusError as exc:
            raise LLMError(f"API error {exc.status_code}: {exc.message}") from exc
        except self._anthropic.APIConnectionError as exc:
            raise LLMError(f"Could not reach the API: {exc}") from exc
        content = [b.model_dump(mode="json", exclude_none=True) for b in response.content]
        return LLMResponse(
            content,
            response.stop_reason or "end_turn",
            response.usage.input_tokens,
            response.usage.output_tokens,
            response.model,
        )


def estimate_tokens(obj: Any) -> int:
    return max(1, len(json.dumps(obj, default=str)) // 4)


@dataclass
class Turn:
    """One scripted model turn: tool calls (name, input) or a final answer."""

    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    final: str = ""


class ScriptedLLM:
    """Replays fixed turns. Token usage is estimated (~4 characters a token) and flagged as such."""

    def __init__(self, turns: Sequence[Turn], model: str = "scripted") -> None:
        self.turns = list(turns)
        self.model = model
        self.calls = 0

    def complete(
        self, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse:
        if self.calls >= len(self.turns):
            raise LLMError("ScriptedLLM ran out of scripted turns.")
        turn = self.turns[self.calls]
        self.calls += 1
        return scripted_response(turn, system, messages, tools, self.model, self.calls)


def scripted_response(
    turn: Turn,
    system: str,
    messages: Sequence[Message],
    tools: Sequence[dict[str, Any]],
    model: str,
    n: int,
) -> LLMResponse:
    if turn.calls:
        content: list[Block] = [
            {"type": "tool_use", "id": f"toolu_{n:02d}_{i}", "name": name, "input": args}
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


def tool_results(messages: Sequence[Message]) -> list[tuple[str, dict[str, Any], bool]]:
    """(tool name, payload, is_error) for every tool result so far, matched to the calls that made
    them.
    """
    names: dict[str, str] = {}
    out = []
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
                    payload = {"raw": block.get("content")}
                out.append(
                    (names.get(block["tool_use_id"], "?"), payload, bool(block.get("is_error")))
                )
    return out
