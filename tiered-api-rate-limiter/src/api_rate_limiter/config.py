"""Plan, route-cost and API-key configuration, loaded from TOML.

The file has three sections::

    [costs]                 # cost units charged per API operation
    journeys = 5

    [plans.free]            # a plan is a list of rules; a request must pass all of them
    rules = [{ name = "burst", algorithm = "token_bucket", limit = 5, window = 1 }]

    [keys.<sha256 of the API key>]
    client = "acme-commute-app"
    plan = "free"

API keys are stored only as SHA-256 hashes, so the config file can be committed or shared
without leaking credentials. Loading validates the whole file up front: unknown
algorithms, keys pointing at missing plans, and operations that cost more than a plan's
smallest limit (and so could never succeed) are all rejected at start-up, not at 3 a.m.
"""

from __future__ import annotations

import hashlib
import sys
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from .algorithms import Algorithm, build

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - exercised only on Python 3.10
    import tomli as tomllib


class ConfigError(ValueError):
    """The rate-limit configuration is invalid."""


@dataclass(frozen=True)
class Rule:
    """One named limit inside a plan, e.g. ``burst`` = token bucket of 5 per second."""

    name: str
    algorithm: Algorithm

    @property
    def policy(self) -> str:
        """Compact description used in the ``RateLimit-Policy`` header: ``5;w=1``."""
        return f"{self.algorithm.limit};w={self.algorithm.window:g}"


@dataclass(frozen=True)
class Plan:
    name: str
    rules: tuple[Rule, ...]


@dataclass(frozen=True)
class Client:
    client_id: str
    plan: str


@dataclass
class Settings:
    """Validated configuration."""

    plans: dict[str, Plan]
    costs: dict[str, int]
    keys: dict[str, Client] = field(default_factory=dict)

    def cost_of(self, operation: str) -> int:
        try:
            return self.costs[operation]
        except KeyError:
            raise ConfigError(f"no cost configured for operation {operation!r}") from None

    def client_for(self, api_key: str) -> Client | None:
        """Look up a client by its raw API key (compared by hash)."""
        return self.keys.get(hash_key(api_key))


def hash_key(api_key: str) -> str:
    """SHA-256 hex digest used to store API keys in config."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def _parse_rule(plan: str, raw: dict[str, Any]) -> Rule:
    missing = {"name", "algorithm", "limit", "window"} - raw.keys()
    if missing:
        raise ConfigError(f"plan {plan!r}: rule is missing {sorted(missing)}")
    try:
        algorithm = build(raw["algorithm"], int(raw["limit"]), float(raw["window"]))
    except ValueError as exc:
        raise ConfigError(f"plan {plan!r}, rule {raw['name']!r}: {exc}") from None
    return Rule(name=str(raw["name"]), algorithm=algorithm)


def parse(data: dict[str, Any]) -> Settings:
    """Validate a decoded TOML document and build :class:`Settings`."""
    costs = {str(k): int(v) for k, v in data.get("costs", {}).items()}
    for op, cost in costs.items():
        if cost < 0:
            raise ConfigError(f"operation {op!r} has a negative cost")

    plans: dict[str, Plan] = {}
    for name, body in data.get("plans", {}).items():
        rules = tuple(_parse_rule(name, r) for r in body.get("rules", []))
        if not rules:
            raise ConfigError(f"plan {name!r} has no rules")
        names = [r.name for r in rules]
        if len(set(names)) != len(names):
            raise ConfigError(f"plan {name!r} has duplicate rule names")
        smallest = min(r.algorithm.limit for r in rules)
        for op, cost in costs.items():
            if cost > smallest:
                raise ConfigError(
                    f"operation {op!r} costs {cost} but plan {name!r} allows only {smallest}; "
                    "it could never succeed"
                )
        plans[name] = Plan(name, rules)
    if not plans:
        raise ConfigError("at least one plan is required")

    keys: dict[str, Client] = {}
    for digest, body in data.get("keys", {}).items():
        if body.get("plan") not in plans:
            raise ConfigError(f"key for client {body.get('client')!r} uses unknown plan {body.get('plan')!r}")
        keys[digest.lower()] = Client(client_id=str(body["client"]), plan=str(body["plan"]))
    return Settings(plans=plans, costs=costs, keys=keys)


def load(path: str | Path | None = None) -> Settings:
    """Load settings from ``path``, or the packaged default ``plans.toml``."""
    if path is None:
        text = resources.files(__package__).joinpath("plans.toml").read_text(encoding="utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    try:
        return parse(tomllib.loads(text))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML: {exc}") from None
