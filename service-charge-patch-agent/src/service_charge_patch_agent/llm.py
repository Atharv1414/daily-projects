"""The model behind a small protocol, so the agent loop never knows which one it is talking to.

- ClaudeClient: live mode through the official Anthropic SDK (Messages API, client tools).
- ScriptedLLM: replays scripted turns. Drives the tests, the eval and the offline `--demo`:
  no key, no network.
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
        return "\n".join(b.get("text", "") for b in self.content if b.get("type") == "text").strip()


class LLMClient(Protocol):
    model: str

    def complete(
        self, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse: ...


def estimate_tokens(value: Any) -> int:
    """About four characters per token: enough to compare offline runs."""
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return max(1, len(text) // 4)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = PRICES.get(model, PRICES[DEFAULT_MODEL])
    return (input_tokens * pin + output_tokens * pout) / 1_000_000


class ClaudeClient:
    """Live mode. Credentials come from the environment (ANTHROPIC_API_KEY or `ant auth login`)."""

    def __init__(self, model: str | None = None, max_tokens: int = 16000) -> None:
        import anthropic

        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)
        self.max_tokens = max_tokens
        self._client = anthropic.Anthropic()

    def complete(
        self, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse:
        import anthropic

        try:
            # If a safety classifier declines, the API retries on a fallback model in the same call.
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
        # Blocks go back to the API unchanged on the next turn (thinking blocks included).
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
    """One scripted model turn: some tool calls, or a final text answer."""

    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    text: str = ""


class ScriptedLLM:
    """Replays a fixed list of turns, pricing them by estimated tokens."""

    def __init__(self, turns: list[Turn], model: str = DEFAULT_MODEL) -> None:
        self.turns = list(turns)
        self.model = model
        self.index = 0

    def complete(
        self, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse:
        if self.index >= len(self.turns):
            raise LLMError("ScriptedLLM ran out of turns")
        turn = self.turns[self.index]
        self.index += 1
        content: list[Block] = [{"type": "text", "text": turn.text}] if turn.text else []
        content += [
            {"type": "tool_use", "id": f"toolu_{self.index:02d}_{i}", "name": name, "input": args}
            for i, (name, args) in enumerate(turn.calls)
        ]
        stop = "tool_use" if turn.calls else "end_turn"
        return LLMResponse(
            content,
            stop,
            estimate_tokens([system, list(messages), list(tools)]),
            estimate_tokens(content),
            self.model,
            estimated_usage=True,
        )
