"""The model behind a small protocol, so the harness never knows which one it is talking to.

- ClaudeClient: the real model through the official Anthropic SDK.
- ScriptedLLM: replays fixed text responses; drives the unit tests with no key or network.
- The simulated assistant in `simulator.py` also follows this protocol for the offline demo.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .errors import LLMError

Message = dict[str, Any]

DEFAULT_MODEL = "claude-sonnet-5-5"
DEFAULT_JUDGE_MODEL = "claude-opus-5-5"
# USD per million tokens (input, output). Offline runs are priced as if they had been live.
PRICES = {
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-haiku-5-5": (0.10, 0.50),
}


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    estimated_usage: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


class LLMClient(Protocol):
    model: str

    def complete(
        self, system: str, messages: Sequence[Message], *, sample: int = 0, max_tokens: int = 1024
    ) -> LLMResponse: ...


def estimate_tokens(text: str) -> int:
    """About four characters per token; good enough to compare runs offline."""
    return max(1, len(text) // 4)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = PRICES.get(model, PRICES[DEFAULT_MODEL])
    return (input_tokens * pin + output_tokens * pout) / 1_000_000


class ClaudeClient:
    """Live mode. Reads ANTHROPIC_API_KEY from the environment; never stores a key."""

    def __init__(self, model: str | None = None, env_var: str = "GATE_MODEL") -> None:
        import anthropic

        self.model = model or os.environ.get(env_var, DEFAULT_MODEL)
        self._client = anthropic.Anthropic()

    def complete(
        self, system: str, messages: Sequence[Message], *, sample: int = 0, max_tokens: int = 1024
    ) -> LLMResponse:
        # `sample` only matters offline; the live model varies between calls by itself.
        import anthropic

        try:
            response = self._client.messages.create(
                model=self.model, max_tokens=max_tokens, system=system, messages=list(messages)
            )
        except anthropic.RateLimitError as exc:
            raise LLMError(f"rate limited: {exc}") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError(f"could not reach the API: {exc}") from exc
        if response.stop_reason == "refusal":
            raise LLMError("the model declined this request")
        text = "".join(b.text for b in response.content if b.type == "text")
        return LLMResponse(
            text, response.usage.input_tokens, response.usage.output_tokens, response.model
        )


class ScriptedLLM:
    """Returns fixed responses in order. A callable response is given (system, messages)."""

    def __init__(
        self,
        responses: Sequence[str | Callable[[str, Sequence[Message]], str] | Exception],
        model: str = DEFAULT_MODEL,
    ) -> None:
        self.responses = list(responses)
        self.model = model
        self.calls: list[tuple[str, list[Message]]] = []

    def complete(
        self, system: str, messages: Sequence[Message], *, sample: int = 0, max_tokens: int = 1024
    ) -> LLMResponse:
        if len(self.calls) >= len(self.responses):
            raise LLMError("ScriptedLLM ran out of responses")
        item = self.responses[len(self.calls)]
        self.calls.append((system, list(messages)))
        if isinstance(item, Exception):
            raise item
        text = item(system, messages) if callable(item) else item
        prompt = system + "".join(str(m["content"]) for m in messages)
        return LLMResponse(
            text, estimate_tokens(prompt), estimate_tokens(text), self.model, estimated_usage=True
        )


def call_with_retry(
    fn: Callable[[], LLMResponse],
    attempts: int = 3,
    base_delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> LLMResponse:
    """Retry transient failures with exponential backoff. Refusals are not retried."""
    last: LLMError | None = None
    for attempt in range(attempts):
        try:
            return fn()
        except LLMError as exc:
            if "declined" in str(exc):
                raise
            last = exc
            if attempt < attempts - 1:
                sleep(base_delay * (2**attempt))
    assert last is not None
    raise last
