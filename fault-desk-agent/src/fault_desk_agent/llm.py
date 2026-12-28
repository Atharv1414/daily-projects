"""One small protocol for the model, with a live client and an offline one."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

Block = dict[str, Any]

DEFAULT_MODEL = "claude-sonnet-5-5"
PRICES = {  # US dollars per million tokens: input, output, cached input
    "claude-sonnet-5-5": (2.0, 10.0, 0.1),
    "claude-sonnet-5-6": (2.0, 10.0, 0.1),
    "claude-opus-5-6": (4.0, 20.0, 0.2),
}
CACHE_WRITE = 1.25
SMALLEST_CACHE = 512


class LLMError(Exception):
    """The model could not be reached or refused to work."""


@dataclass(frozen=True)
class Reply:
    content: list[Block]
    stop_reason: str
    model: str
    usage: dict[str, int] = field(default_factory=dict)

    @property
    def context(self) -> int:
        """Everything the model had to read for this reply."""
        u = self.usage
        return sum(
            u.get(k, 0)
            for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )

    @property
    def cost_usd(self) -> float:
        per_in, per_out, per_cached = PRICES.get(self.model, PRICES[DEFAULT_MODEL])
        u = self.usage
        return (
            u.get("input_tokens", 0) * per_in
            + u.get("cache_creation_input_tokens", 0) * per_in * CACHE_WRITE
            + u.get("cache_read_input_tokens", 0) * per_cached
            + u.get("output_tokens", 0) * per_out
        ) / 1_000_000


class LLMClient(Protocol):
    def reply(self, system: str, messages: list[Block], tools: list[Block]) -> Reply: ...


class ClaudeClient:
    """Live mode. Credentials come from ANTHROPIC_API_KEY or an `ant auth login` sign-in."""

    def __init__(self, model: str | None = None) -> None:
        import anthropic

        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)
        self._client = anthropic.Anthropic()

    def reply(self, system: str, messages: list[Block], tools: list[Block]) -> Reply:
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
        usage = response.usage.model_dump(exclude_none=True)
        return Reply(
            # Sent back exactly as received, thinking blocks included, because the API checks them.
            [block.model_dump(mode="json", exclude_none=True) for block in response.content],
            response.stop_reason or "unknown",
            response.model,
            {k: v for k, v in usage.items() if isinstance(v, int)},
        )


def tokens(value: Any) -> int:
    """An estimate, at four characters to a token."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return max(1, len(text) // 4)


class CacheMeter:
    """Works out what a prompt cache would do with each request.

    The cache matches from the front: tools, then system, then messages. The first difference ends
    the match, and everything after it is paid for in full again.
    """

    def __init__(self, warm: bool = False) -> None:
        self._before: list[str] = []
        self._warm = warm
        """Whether another case has just used the same tools and system prompt."""

    def read(self, system: str, messages: list[Block], tools: list[Block]) -> dict[str, int]:
        definitions = {
            t["name"]: {k: v for k, v in t.items() if k != "defer_loading"} for t in tools
        }
        shown = [definitions[t["name"]] for t in tools if not t.get("defer_loading")]
        pieces = [json.dumps(d) for d in shown] + [system]
        for message in messages:
            content = message["content"]
            for block in [content] if isinstance(content, str) else content:
                pieces.append(json.dumps(self._expanded(block, definitions)))
        if self._warm and not self._before:
            self._before = pieces[: len(shown) + 1]
        same = 0
        for old, new in zip(self._before, pieces, strict=False):
            if old != new:
                break
            same += tokens(new)
        total = sum(tokens(p) for p in pieces)
        self._before = pieces
        cached = same if same >= SMALLEST_CACHE else 0
        return {
            "input_tokens": 0,
            "cache_read_input_tokens": cached,
            "cache_creation_input_tokens": total - cached,
        }

    @staticmethod
    def _expanded(block: Any, definitions: dict[str, Block]) -> Any:
        """A reference to a tool costs what the tool's definition costs, at the place it appears."""
        if not isinstance(block, dict) or not isinstance(block.get("content"), list):
            return block
        inner = [
            definitions[c["tool_name"]] if c.get("type") == "tool_reference" else c
            for c in block["content"]
        ]
        return {**block, "content": inner}


class Player(Protocol):
    """Decides what an offline model does next."""

    def next(self, messages: list[Block], tools: list[Block]) -> list[Block]: ...


class ScriptedLLM:
    """Offline. The player chooses the calls and this class does a real client's bookkeeping."""

    def __init__(self, player: Player, model: str = DEFAULT_MODEL, warm: bool = False) -> None:
        self._player = player
        self._meter = CacheMeter(warm)
        self._calls = 0
        self.model = model

    def reply(self, system: str, messages: list[Block], tools: list[Block]) -> Reply:
        usage = self._meter.read(system, messages, tools)
        blocks = self._player.next(messages, tools)
        for block in blocks:
            if block["type"] == "tool_use":
                self._calls += 1
                block.setdefault("id", f"call_{self._calls}")
        acting = any(b["type"] == "tool_use" for b in blocks)
        usage["output_tokens"] = sum(tokens(b) for b in blocks)
        return Reply(blocks, "tool_use" if acting else "end_turn", self.model, usage)
