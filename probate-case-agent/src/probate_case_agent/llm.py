"""One small protocol for the model, with a live client and a scripted one."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from .errors import LLMError

DEFAULT_MODEL = "claude-sonnet-5-5"
PRICES = {  # US dollars per million tokens: input, output, cached input
    "claude-sonnet-5-5": (2.0, 10.0, 0.1),
    "claude-sonnet-5-6": (2.0, 10.0, 0.1),
    "claude-opus-5-6": (4.0, 20.0, 0.2),
}


@dataclass(frozen=True)
class Reply:
    content: list[dict[str, Any]]
    stop_reason: str
    model: str
    usage: dict[str, int] = field(default_factory=dict)

    @property
    def cost_usd(self) -> float:
        per_in, per_out, per_cached = PRICES.get(self.model, PRICES[DEFAULT_MODEL])
        u = self.usage
        return (
            u.get("input_tokens", 0) * per_in
            + u.get("cache_creation_input_tokens", 0) * per_in * 1.25
            + u.get("cache_read_input_tokens", 0) * per_cached
            + u.get("output_tokens", 0) * per_out
        ) / 1_000_000


class LLMClient(Protocol):
    model: str

    def reply(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Reply: ...


class ClaudeClient:
    """Live mode. Credentials come from ANTHROPIC_API_KEY or an `ant auth login` sign-in."""

    def __init__(self, model: str | None = None) -> None:
        import anthropic

        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)
        self._client = anthropic.Anthropic()

    def reply(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Reply:
        import anthropic

        try:
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=messages,
                tools=tools,
                output_config={"effort": "medium"},
                cache_control={"type": "ephemeral"},
                # If a safety check declines the request, the API retries it on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.RateLimitError:
            raise LLMError("the model is busy") from None
        except anthropic.APIStatusError as exc:
            raise LLMError(f"the API returned {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("could not reach the API") from exc
        # Blocks are journalled exactly as received, thinking blocks too. The API checks that they
        # come back unchanged, and a resumed run has to pass the same check.
        usage = response.usage.model_dump(exclude_none=True)
        return Reply(
            [block.model_dump(mode="json", exclude_none=True) for block in response.content],
            response.stop_reason or "unknown",
            response.model,
            {k: v for k, v in usage.items() if isinstance(v, int)},
        )


class ScriptedLLM:
    """Offline. A function of the conversation, so the same conversation gets the same answer."""

    model = DEFAULT_MODEL

    def __init__(self, decide: Callable[[list[dict[str, Any]]], list[dict[str, Any]]]) -> None:
        self._decide = decide
        self.calls = 0

    def reply(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Reply:
        self.calls += 1
        blocks = self._decide(messages)
        for i, block in enumerate(blocks):
            if block["type"] == "tool_use":
                block.setdefault("id", f"call_{len(messages)}_{i}")
        acting = any(b["type"] == "tool_use" for b in blocks)
        return Reply(
            blocks,
            "tool_use" if acting else "end_turn",
            self.model,
            # An estimate, at four characters to a token.
            {
                "input_tokens": len(system + str(messages) + str(tools)) // 4,
                "output_tokens": len(str(blocks)) // 4,
            },
        )
