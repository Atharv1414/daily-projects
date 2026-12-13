"""Asset definitions and the asset graph."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .partitions import PartitionMapping, PartitionsDef, Unpartitioned


class GraphError(ValueError):
    """The asset graph is malformed: unknown dependency, duplicate name or a cycle."""


@dataclass(frozen=True)
class CheckResult:
    """A data-quality check on one materialisation. A failing blocking check fails the step."""

    name: str
    passed: bool
    detail: str = ""
    blocking: bool = True


@dataclass
class Output:
    """What an asset function returns.

    ``content_hash`` should be a hash of the partition's stored contents. When it is given, the
    partition's data version *is* that hash, so a recomputation that produces identical data does
    not make anything downstream stale ("early cutoff"). Without it the data version is derived
    from the code version and input versions, and every recomputation propagates.
    """

    rows: int = 0
    content_hash: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    checks: list[CheckResult] = field(default_factory=list)


@dataclass(frozen=True)
class Dep:
    asset: str
    mapping: PartitionMapping


@dataclass(frozen=True)
class FreshnessPolicy:
    """The previous day's partition must be materialised and current by this UK hour."""

    deadline_hour: int


@dataclass
class AssetContext:
    asset: str
    partition: str
    as_of: date
    upstream: dict[str, list[str]]
    resources: dict[str, Any]
    log: logging.Logger


@dataclass
class AssetDef:
    name: str
    fn: Callable[[AssetContext], Output]
    partitions: PartitionsDef = field(default_factory=Unpartitioned)
    deps: tuple[Dep, ...] = ()
    code_version: str = "1"
    source_fingerprint: Callable[[AssetContext], str | None] | None = None
    retries: int = 0
    pool: str | None = None
    freshness: FreshnessPolicy | None = None
    group: str = "default"
    description: str = ""

    @property
    def is_source(self) -> bool:
        return self.source_fingerprint is not None


class AssetGraph:
    def __init__(self, assets: list[AssetDef] | None = None) -> None:
        self._assets: dict[str, AssetDef] = {}
        for a in assets or []:
            self.add(a)

    def add(self, asset: AssetDef) -> AssetDef:
        if asset.name in self._assets:
            raise GraphError(f"duplicate asset {asset.name!r}")
        self._assets[asset.name] = asset
        return asset

    def asset(self, **kwargs: Any) -> Callable[[Callable[[AssetContext], Output]], AssetDef]:
        """Decorator: ``@graph.asset(partitions=..., deps=...)``; the function name is the asset."""

        def register(fn: Callable[[AssetContext], Output]) -> AssetDef:
            name = kwargs.pop("name", fn.__name__)
            return self.add(AssetDef(name=name, fn=fn, **kwargs))

        return register

    def __getitem__(self, name: str) -> AssetDef:
        try:
            return self._assets[name]
        except KeyError:
            raise GraphError(f"unknown asset {name!r}") from None

    def __contains__(self, name: str) -> bool:
        return name in self._assets

    @property
    def names(self) -> list[str]:
        return list(self._assets)

    def downstream(self, name: str) -> list[str]:
        return [a.name for a in self._assets.values() if any(d.asset == name for d in a.deps)]

    def topo_order(self) -> list[str]:
        """Kahn's algorithm, ties broken by declaration order so plans are deterministic."""
        for a in self._assets.values():
            for d in a.deps:
                if d.asset not in self._assets:
                    raise GraphError(f"{a.name} depends on unknown asset {d.asset!r}")
        indegree = {n: len(a.deps) for n, a in self._assets.items()}
        order: list[str] = []
        ready = [n for n in self._assets if indegree[n] == 0]
        while ready:
            n = ready.pop(0)
            order.append(n)
            for child in self.downstream(n):
                indegree[child] -= sum(1 for d in self[child].deps if d.asset == n)
                if indegree[child] == 0:
                    ready.append(child)
        if len(order) != len(self._assets):
            stuck = sorted(set(self._assets) - set(order))
            raise GraphError(f"cycle among {stuck}")
        return order

    def upstream_partitions(self, name: str, partition: str, as_of: date) -> dict[str, list[str]]:
        asset = self[name]
        return {
            d.asset: d.mapping.upstream_keys(partition, self[d.asset].partitions.keys(as_of))
            for d in asset.deps
        }

    def select(self, spec: str) -> list[str]:
        """``*`` for all, ``name``, ``name+`` (and downstream), ``+name`` (and upstream), commas."""
        if spec in ("*", ""):
            return self.topo_order()
        chosen: set[str] = set()
        for part in (p.strip() for p in spec.split(",")):
            base = part.strip("+")
            self[base]
            chosen.add(base)
            if part.endswith("+"):
                chosen |= self._closure(base, downstream=True)
            if part.startswith("+"):
                chosen |= self._closure(base, downstream=False)
        return [n for n in self.topo_order() if n in chosen]

    def _closure(self, name: str, downstream: bool) -> set[str]:
        seen: set[str] = set()
        stack = [name]
        while stack:
            n = stack.pop()
            nxt = self.downstream(n) if downstream else [d.asset for d in self[n].deps]
            for m in nxt:
                if m not in seen:
                    seen.add(m)
                    stack.append(m)
        return seen
