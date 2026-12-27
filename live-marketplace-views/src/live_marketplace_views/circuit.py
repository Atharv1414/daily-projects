"""Wires the operators of many views into one graph and pushes changes through it."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from live_marketplace_views.errors import StateError
from live_marketplace_views.operators import Operator, build
from live_marketplace_views.plan import Plan, Source
from live_marketplace_views.zset import ZSet


@dataclass
class NodeStats:
    label: str
    used_by: tuple[str, ...]
    rows_in: int = 0
    rows_out: int = 0
    seconds: float = 0.0
    remembered: int = 0


@dataclass
class _Node:
    plan: Plan
    operator: Operator | None  # None for a source
    inputs: tuple[int, ...]
    stats: NodeStats


class Circuit:
    def __init__(self, views: Mapping[str, Plan]) -> None:
        self.views = dict(views)
        self._nodes: list[_Node] = []
        self._position: dict[Plan, int] = {}
        for name, plan in self.views.items():
            self._place(plan, name)
        text = "\n".join(f"{name}: {plan.sql()}" for name, plan in self.views.items())
        self.fingerprint = hashlib.sha256(text.encode()).hexdigest()

    def _place(self, plan: Plan, view: str) -> int:
        """Inputs first, and each distinct plan once, however many views contain it."""
        inputs = tuple(self._place(node, view) for node in plan.inputs)
        if plan in self._position:
            node = self._nodes[self._position[plan]]
            if view not in node.stats.used_by:
                node.stats.used_by += (view,)
            return self._position[plan]
        operator = None if isinstance(plan, Source) else build(plan)
        self._nodes.append(_Node(plan, operator, inputs, NodeStats(plan.label(), (view,))))
        self._position[plan] = len(self._nodes) - 1
        return self._position[plan]

    def step(self, changes: Mapping[str, ZSet]) -> dict[str, ZSet]:
        """One batch of table changes in, the change of every view out."""
        outputs: list[ZSet] = []
        for node in self._nodes:
            if isinstance(node.plan, Source):
                outputs.append(changes.get(node.plan.table, _NOTHING))
                continue
            inputs = [outputs[i] for i in node.inputs]
            if not any(inputs):
                outputs.append(_NOTHING)
                continue
            assert node.operator is not None
            started = time.perf_counter()
            result = node.operator.step(*inputs)
            node.stats.seconds += time.perf_counter() - started
            node.stats.rows_in += sum(map(len, inputs))
            node.stats.rows_out += len(result)
            outputs.append(result)
        return {name: outputs[self._position[plan]] for name, plan in self.views.items()}

    def stats(self) -> list[NodeStats]:
        for node in self._nodes:
            node.stats.remembered = node.operator.size() if node.operator else 0
        return [node.stats for node in self._nodes]

    def save(self) -> list[Any]:
        return [node.operator.save() if node.operator else None for node in self._nodes]

    def load(self, state: list[Any]) -> None:
        if len(state) != len(self._nodes):
            raise StateError("the stored state belongs to different views")
        for node, saved in zip(self._nodes, state, strict=True):
            if node.operator and saved is not None:
                node.operator.load(saved)


_NOTHING = ZSet()
