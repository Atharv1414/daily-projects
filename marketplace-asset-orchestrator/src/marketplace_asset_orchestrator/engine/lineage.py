"""Renders the asset graph as Mermaid, optionally coloured by how much of each asset is stale."""

from __future__ import annotations

from collections import Counter

from .assets import AssetGraph
from .partitions import (
    AllPartitions,
    DaysOfMonth,
    DayWindow,
    Identity,
    MonthOfDay,
    PartitionMapping,
)
from .status import StatusResolver


def describe_mapping(m: PartitionMapping) -> str:
    if isinstance(m, Identity):
        return "same day"
    if isinstance(m, AllPartitions):
        return "all"
    if isinstance(m, DaysOfMonth):
        return "days of month"
    if isinstance(m, MonthOfDay):
        return "its month"
    if isinstance(m, DayWindow):
        return f"D-{m.back}..D+{m.forward}"
    return type(m).__name__


def mermaid(graph: AssetGraph, resolver: StatusResolver | None = None) -> str:
    lines = ["flowchart LR"]
    for name in graph.topo_order():
        a = graph[name]
        label = f"{name}<br/><i>{type(a.partitions).__name__.replace('Partitions', '').lower()}</i>"
        if resolver is not None:
            counts = Counter(
                "unavailable" if s.unavailable else ("stale" if s.stale else "fresh")
                for s in (resolver.status(name, k) for k in resolver.keys(name))
            )
            label += f"<br/>{counts['fresh']} fresh / {counts['stale']} stale"
            css = "stale" if counts["stale"] else "fresh"
            lines.append(f'    {name}["{label}"]:::{css}')
        else:
            lines.append(f'    {name}["{label}"]')
    for name in graph.topo_order():
        for d in graph[name].deps:
            lines.append(f"    {d.asset} -->|{describe_mapping(d.mapping)}| {name}")
    if resolver is not None:
        lines.append("    classDef fresh fill:#dff3e4,stroke:#2e8b57")
        lines.append("    classDef stale fill:#fde2e1,stroke:#c0392b")
    return "\n".join(lines)
