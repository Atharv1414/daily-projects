"""Optional language-model answer writer, behind a small protocol.

The deterministic reader decides *what* the answer is and which passages support it. A model may
then phrase it for a student. Its output is checked: every [P###] it cites must be one of the
passages it was given, and a reply that cites nothing, or cites a passage it was not shown, is
rejected in favour of the plain answer. Tests and `--demo` use `ScriptedLLM`; live mode reads
ANTHROPIC_API_KEY from the environment.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Protocol

from .corpus import Passage
from .reader import Answer

CITATION = re.compile(r"\[(P\d{3})\]")
SYSTEM = (
    "You answer students' questions about the Northfold University course handbook. "
    "Use only the passages given. Cite every passage you rely on as [P###]. "
    "If the reader's finding is a refusal, explain briefly what is missing and suggest who to ask; "
    "never guess."
)


class LLMClient(Protocol):
    def complete(self, system: str, prompt: str) -> str: ...


@dataclass
class ScriptedLLM:
    """Replays canned replies in order; records prompts so tests can inspect them."""

    replies: list[str]
    prompts: list[str] = field(default_factory=list)

    def complete(self, system: str, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else ""


class ClaudeClient:
    def __init__(self, model: str | None = None) -> None:
        import anthropic  # optional dependency: pip install -e ".[llm]"

        self.model = model or os.environ.get("AGENT_MODEL", "claude-sonnet-5-5")
        self.client = anthropic.Anthropic()

    def complete(self, system: str, prompt: str) -> str:
        msg = self.client.messages.create(
            model=self.model,
            max_tokens=400,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(block.text for block in msg.content if getattr(block, "type", "") == "text")


def build_prompt(question: str, passages: list[Passage], answer: Answer) -> str:
    context = "\n".join(f"[{p.pid}] {p.heading}: {p.text}" for p in passages)
    finding = (
        f"REFUSE: {answer.reason}"
        if answer.refused
        else f"{answer.text} (from {', '.join(answer.citations)})"
    )
    return (
        f"Passages:\n{context}\n\nQuestion: {question}\nReader's finding: {finding}\n\n"
        "Write a two-sentence answer."
    )


def plain(answer: Answer) -> str:
    if answer.refused:
        return f"The handbook does not tell me. {answer.reason}"
    return f"{answer.text} [{'] ['.join(answer.citations)}]"


def phrase(
    question: str, passages: list[Passage], answer: Answer, llm: LLMClient | None
) -> tuple[str, list[str]]:
    """The student-facing answer and any problems found in the model's reply."""
    if llm is None:
        return plain(answer), []
    reply = llm.complete(SYSTEM, build_prompt(question, passages, answer)).strip()
    problems = []
    cited = set(CITATION.findall(reply))
    allowed = {p.pid for p in passages}
    if not reply:
        problems.append("empty reply")
    if cited - allowed:
        problems.append(f"cited passages it was not given: {sorted(cited - allowed)}")
    if not answer.refused and not cited:
        problems.append("no citations")
    if not answer.refused and answer.text.lower() not in reply.lower():
        problems.append("reply does not contain the reader's answer")
    return (plain(answer) if problems else reply), problems
