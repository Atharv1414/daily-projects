"""Prompt versions live as plain files in `prompts/`, so a prompt change is a normal code review."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from .domain import Case
from .errors import ConfigError

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
USER_HEADER = "Customer message:\n"
REQUIRED_MARKERS = ("category", "urgency", "escalate", "reply")


@dataclass(frozen=True)
class Prompt:
    name: str
    text: str

    @property
    def sha(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()[:12]


def load_prompt(name: str, directory: Path = PROMPTS_DIR) -> Prompt:
    """Load `<directory>/<name>.md`. The prompt must ask for every field of the output contract."""
    path = directory / f"{name}.md"
    if not path.is_file():
        known = ", ".join(sorted(p.stem for p in directory.glob("*.md"))) or "none"
        raise ConfigError(f"no prompt called {name!r} in {directory} (known: {known})")
    text = path.read_text(encoding="utf-8").strip()
    missing = [m for m in REQUIRED_MARKERS if m not in text]
    if missing:
        raise ConfigError(f"prompt {name!r} never mentions the output field(s): {missing}")
    return Prompt(name, text)


def list_prompts(directory: Path = PROMPTS_DIR) -> list[str]:
    return sorted(p.stem for p in directory.glob("*.md"))


def render_user(case: Case) -> str:
    return USER_HEADER + case.message


def extract_customer_message(content: str) -> str:
    if not content.startswith(USER_HEADER):
        raise ValueError("user turn is not in the harness format")
    return content[len(USER_HEADER) :]
