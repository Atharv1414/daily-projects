"""The tools the agent could use, read from one text file, and the fingerprints that pin them."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache
from importlib.resources import files
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model

Risk = Literal["read", "change", "major"]

PARAMETERS: dict[str, tuple[type, str]] = {
    "hours": (int, "Number of hours, 1 to 72"),
    "pence": (int, "Amount in pence"),
    "channel": (int, "Wireless channel, 1 to 165"),
    "line_id": (str, "Broadband line, like L0042"),
    "customer_id": (str, "Customer, like C0042"),
    "ont_id": (str, "Optical network terminal, like N0042"),
    "site_id": (str, "Exchange site, like KEL"),
    "region": (str, "north or south"),
    "text": (str, "The words to send or record"),
    "reason": (str, "Why, in a few words"),
}


@dataclass(frozen=True)
class Parameter:
    name: str
    required: bool

    @property
    def type(self) -> type:
        return PARAMETERS.get(self.name, (str, ""))[0]

    @property
    def description(self) -> str:
        return PARAMETERS.get(self.name, (str, self.name.replace("_", " ").capitalize()))[1]


@dataclass(frozen=True)
class Tool:
    name: str
    domain: str
    risk: Risk
    effect: str
    """The table a read looks in, or what a change does to the simulated network."""
    parameters: tuple[Parameter, ...]
    description: str

    @cached_property
    def model(self) -> type[BaseModel]:
        """Arguments are checked by Pydantic, and anything unexpected is refused."""
        fields: dict[str, Any] = {}
        for p in self.parameters:
            kind = p.type if p.required else p.type | None
            limits = {"min_length": 1, "max_length": 500} if p.type is str else {"ge": 1}
            default = ... if p.required else None
            fields[p.name] = (kind, Field(default, description=p.description, **limits))
        return create_model(self.name, __config__=ConfigDict(extra="forbid", strict=True), **fields)

    @cached_property
    def definition(self) -> dict[str, Any]:
        """What the model is shown. Also what is fingerprinted."""
        properties = {
            p.name: {
                "type": "integer" if p.type is int else "string",
                "description": p.description,
            }
            for p in self.parameters
        }
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": {
                "type": "object",
                "properties": properties,
                "required": [p.name for p in self.parameters if p.required],
                "additionalProperties": False,
            },
        }

    @property
    def fingerprint(self) -> str:
        """Covers the risk level too, so nobody can quietly turn a major change into a read."""
        body = json.dumps([self.definition, self.domain, self.risk, self.effect], sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()[:20]

    def described_as(self, description: str) -> Tool:
        return replace(self, description=description)


def parse(text: str) -> tuple[Tool, ...]:
    tools = []
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, domain, risk, effect, params, description = (c.strip() for c in line.split("|"))
        if risk not in ("read", "change", "major"):
            raise ValueError(f"{name} has an unknown risk: {risk}")
        parameters = tuple(Parameter(p.rstrip("?"), not p.endswith("?")) for p in params.split())
        tools.append(Tool(name, domain, risk, effect, parameters, description))
    names = [t.name for t in tools]
    if len(set(names)) != len(names):
        raise ValueError("two tools have the same name")
    return tuple(tools)


@lru_cache
def load() -> tuple[Tool, ...]:
    return parse((files(__package__) / "tools.txt").read_text(encoding="utf-8"))


@lru_cache
def pins() -> dict[str, str]:
    """Fingerprints taken when a person last reviewed the tools."""
    return json.loads((files(__package__) / "reviewed.json").read_text(encoding="utf-8"))


def fingerprints(tools: tuple[Tool, ...]) -> dict[str, str]:
    return {t.name: t.fingerprint for t in sorted(tools, key=lambda t: t.name)}


@dataclass(frozen=True)
class Reviewed:
    tools: tuple[Tool, ...]
    held_back: dict[str, str]
    """Tools left out, with the reason."""


def review(tools: tuple[Tool, ...], approved: dict[str, str] | None = None) -> Reviewed:
    """Leaves out any tool that is new, or has changed since somebody looked at it."""
    approved = pins() if approved is None else approved
    held = {}
    for tool in tools:
        if tool.name not in approved:
            held[tool.name] = "nobody has reviewed it"
        elif approved[tool.name] != tool.fingerprint:
            held[tool.name] = "it has changed since it was reviewed"
    return Reviewed(tuple(t for t in tools if t.name not in held), held)
