"""Data versions and staleness.

A partition is *stale* when what it was built from is no longer what it would be built from now:

* ``missing``          never materialised
* ``code_changed``     the asset's ``code_version`` differs from the one recorded
* ``source_changed``   (source assets) the landing file's fingerprint differs from the recorded one
* ``upstream_changed`` an upstream partition's current data version differs from the version this
                       partition recorded when it was built, or the set of upstream partitions
                       changed (a new day entered its window)
* ``upstream_stale``   it is fine itself, but something it reads is stale, so it *may* change.
                       Only this reason is "conditional": after the upstream is rebuilt the
                       partition is checked again and skipped if nothing it reads changed.

A partition whose source file is missing is *unavailable*, and so is anything that reads it.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .assets import AssetContext, AssetGraph
from .catalog import Catalog

MISSING = "missing"
CODE_CHANGED = "code_changed"
SOURCE_CHANGED = "source_changed"
UPSTREAM_CHANGED = "upstream_changed"
UPSTREAM_STALE = "upstream_stale"

log = logging.getLogger("tidemark.status")


def derived_version(code_version: str, inputs: dict[str, str]) -> str:
    payload = json.dumps({"code": code_version, "inputs": inputs}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def input_key(asset: str, partition: str) -> str:
    return f"{asset}/{partition}"


@dataclass(frozen=True)
class PartitionStatus:
    asset: str
    partition: str
    reasons: tuple[str, ...] = ()
    unavailable: bool = False

    @property
    def stale(self) -> bool:
        return bool(self.reasons)

    @property
    def conditional(self) -> bool:
        return self.reasons == (UPSTREAM_STALE,)


@dataclass
class StatusResolver:
    graph: AssetGraph
    catalog: Catalog
    as_of: date
    resources: dict[str, Any] = field(default_factory=dict)
    _status: dict[tuple[str, str], PartitionStatus] = field(default_factory=dict)
    _fingerprints: dict[tuple[str, str], str | None] = field(default_factory=dict)
    _current: dict[tuple[str, str], Any] | None = None

    def keys(self, asset: str) -> list[str]:
        return self.graph[asset].partitions.keys(self.as_of)

    def fingerprint(self, asset: str, partition: str) -> str | None:
        key = (asset, partition)
        if key not in self._fingerprints:
            a = self.graph[asset]
            ctx = AssetContext(asset, partition, self.as_of, {}, self.resources, log)
            self._fingerprints[key] = a.source_fingerprint(ctx) if a.source_fingerprint else None
        return self._fingerprints[key]

    def expected_inputs(self, asset: str, partition: str) -> dict[str, str | None]:
        """The upstream data versions this partition would be built from right now."""
        current = self._versions()
        expected: dict[str, str | None] = {}
        for dep, keys in self.graph.upstream_partitions(asset, partition, self.as_of).items():
            for k in keys:
                cv = current.get((dep, k))
                expected[input_key(dep, k)] = cv.data_version if cv else None
        return expected

    def own_reasons(self, asset: str, partition: str) -> tuple[tuple[str, ...], bool]:
        """Reasons from this partition's own record only, and whether it is unavailable."""
        a = self.graph[asset]
        cur = self._versions().get((asset, partition))
        if a.is_source:
            fp = self.fingerprint(asset, partition)
            if fp is None:
                return (), True
            if cur is None:
                return (MISSING,), False
            return ((SOURCE_CHANGED,) if cur.data_version != fp else ()), False
        if cur is None:
            return (MISSING,), False
        reasons: list[str] = []
        if cur.code_version != a.code_version:
            reasons.append(CODE_CHANGED)
        expected = self.expected_inputs(asset, partition)
        if any(v is None for v in expected.values()) or expected != cur.input_versions:
            reasons.append(UPSTREAM_CHANGED)
        return tuple(reasons), False

    def status(self, asset: str, partition: str) -> PartitionStatus:
        key = (asset, partition)
        if key in self._status:
            return self._status[key]
        reasons, unavailable = self.own_reasons(asset, partition)
        upstream_stale = False
        for dep, keys in self.graph.upstream_partitions(asset, partition, self.as_of).items():
            for k in keys:
                up = self.status(dep, k)
                unavailable = unavailable or up.unavailable
                upstream_stale = upstream_stale or up.stale
        if upstream_stale and UPSTREAM_STALE not in reasons:
            reasons = (*reasons, UPSTREAM_STALE)
        result = PartitionStatus(asset, partition, reasons, unavailable)
        self._status[key] = result
        return result

    def table(self) -> list[PartitionStatus]:
        return [self.status(a, k) for a in self.graph.topo_order() for k in self.keys(a)]

    def _versions(self) -> dict[tuple[str, str], Any]:
        if self._current is None:
            self._current = self.catalog.all_current()
        return self._current
