"""Turns a selection ("these assets, these partitions") into an ordered list of steps.

Only stale partitions are planned (unless forced), plus every stale upstream partition the
targets read, because building on a stale input would bake the staleness in.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .partitions import UNPARTITIONED_KEY, parse_range
from .status import StatusResolver


@dataclass(frozen=True)
class Step:
    asset: str
    partition: str
    reasons: tuple[str, ...]
    conditional: bool

    @property
    def key(self) -> tuple[str, str]:
        return (self.asset, self.partition)


@dataclass
class Plan:
    steps: list[Step]
    deps: dict[tuple[str, str], set[tuple[str, str]]]
    up_to_date: int = 0
    unavailable: list[tuple[str, str]] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.steps)

    def describe(self, limit: int = 25) -> str:
        lines = [
            f"{len(self.steps)} steps ({sum(s.conditional for s in self.steps)} conditional), "
            f"{self.up_to_date} partitions already up to date, "
            f"{len(self.unavailable)} unavailable"
        ]
        for s in self.steps[:limit]:
            flag = "?" if s.conditional else " "
            lines.append(f"  {flag} {s.asset:<28} {s.partition:<10} {', '.join(s.reasons)}")
        if len(self.steps) > limit:
            lines.append(f"  ... {len(self.steps) - limit} more")
        return "\n".join(lines)


def select_keys(keys: list[str], spec: str | None) -> list[str]:
    """Applies a daily range to daily, monthly or unpartitioned keys alike."""
    if spec is None or keys == [UNPARTITIONED_KEY]:
        return keys
    if keys and len(keys[0]) == 7 and ".." in spec:
        low, high = spec.split("..", 1)
        return parse_range(f"{low[:7]}..{high[:7]}", keys)
    return parse_range(spec, keys)


def build_plan(
    resolver: StatusResolver,
    selection: list[str],
    partitions: str | None = None,
    force: bool = False,
) -> Plan:
    graph = resolver.graph
    order = {name: i for i, name in enumerate(graph.topo_order())}
    planned: dict[tuple[str, str], Step] = {}
    unavailable: list[tuple[str, str]] = []
    visited: set[tuple[str, str]] = set()
    up_to_date = 0

    def visit(asset: str, partition: str, forced: bool) -> None:
        nonlocal up_to_date
        key = (asset, partition)
        if key in visited and not (forced and key not in planned):
            return
        visited.add(key)
        status = resolver.status(asset, partition)
        if status.unavailable:
            unavailable.append(key)
            return
        if not status.stale and not forced:
            up_to_date += 1
            return
        reasons = status.reasons or ("forced",)
        planned[key] = Step(asset, partition, reasons, status.conditional and not forced)
        for dep, keys in graph.upstream_partitions(asset, partition, resolver.as_of).items():
            for k in keys:
                if resolver.status(dep, k).stale:
                    visit(dep, k, False)

    for asset in selection:
        for partition in select_keys(resolver.keys(asset), partitions):
            visit(asset, partition, force)

    steps = sorted(planned.values(), key=lambda s: (order[s.asset], s.partition))
    deps: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for s in steps:
        ups = graph.upstream_partitions(s.asset, s.partition, resolver.as_of)
        deps[s.key] = {(d, k) for d, keys in ups.items() for k in keys if (d, k) in planned}
    return Plan(steps, deps, up_to_date, unavailable)
