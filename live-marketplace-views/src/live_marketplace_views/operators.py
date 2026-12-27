"""Operators that turn a change of their input into the change of their output.

Each keeps only what it needs to do that. Not one of them ever reads its whole input again.
"""

from __future__ import annotations

import heapq
from bisect import bisect_left, insort
from collections import Counter
from functools import total_ordering
from typing import Any

from live_marketplace_views.errors import StateError
from live_marketplace_views.plan import (
    Aggregate,
    Distinct,
    Filter,
    GroupBy,
    Join,
    Plan,
    Project,
    TopK,
    UnionAll,
)
from live_marketplace_views.zset import Row, Value, ZSet


class Operator:
    """``step`` takes one change per input and returns the change of the output."""

    def step(self, *deltas: ZSet) -> ZSet:
        raise NotImplementedError

    def save(self) -> Any:
        """State as plain lists, numbers and strings, or None if there is none."""
        return None

    def load(self, state: Any) -> None:
        if state is not None:
            raise StateError(f"{type(self).__name__} keeps no state, but some was stored for it")

    def size(self) -> int:
        """How many rows the operator has to remember."""
        return 0


class FilterOperator(Operator):
    def __init__(self, plan: Filter) -> None:
        self._keep = plan.condition.bind(plan.source.columns)

    def step(self, *deltas: ZSet) -> ZSet:
        keep = self._keep
        return ZSet((row, weight) for row, weight in deltas[0].items() if keep(row) is True)


class ProjectOperator(Operator):
    def __init__(self, plan: Project) -> None:
        self._outputs = [e.bind(plan.source.columns) for _, e in plan.outputs]

    def step(self, *deltas: ZSet) -> ZSet:
        outputs = self._outputs
        return ZSet((tuple(f(row) for f in outputs), weight) for row, weight in deltas[0].items())


class UnionAllOperator(Operator):
    def step(self, *deltas: ZSet) -> ZSet:
        result = ZSet(deltas[0].items())
        result.update(deltas[1])
        return result


class Index:
    """Rows of one side of a join, found by key."""

    def __init__(self, columns: tuple[str, ...], on: tuple[str, ...]) -> None:
        self._positions = [columns.index(name) for name in on]
        self.rows: dict[Row, ZSet] = {}

    def key(self, row: Row) -> Row | None:
        """None if any part is NULL, because NULL is equal to nothing."""
        key = tuple(row[i] for i in self._positions)
        return None if None in key else key

    def get(self, key: Row | None) -> ZSet:
        return self.rows.get(key, _EMPTY) if key is not None else _EMPTY

    def update(self, delta: ZSet) -> None:
        for row, weight in delta.items():
            key = self.key(row)
            if key is None:
                continue
            group = self.rows.setdefault(key, ZSet())
            group.add(row, weight)
            if not group:
                del self.rows[key]

    def save(self) -> list[Any]:
        return [[list(row), w] for group in self.rows.values() for row, w in group.items()]

    def load(self, state: list[Any]) -> None:
        self.rows = {}
        self.update(ZSet((tuple(row), weight) for row, weight in state))

    def size(self) -> int:
        return sum(len(group) for group in self.rows.values())


class JoinOperator(Operator):
    """Change of A x B = (change of A) x (old B) + (new A) x (change of B).

    A left join adds the rows of A that match nothing, extended with NULLs. Those come and go when
    the last match of a key disappears or its first one arrives.
    """

    def __init__(self, plan: Join) -> None:
        self._left = Index(plan.left.columns, plan.on)
        self._right = Index(plan.right.columns, plan.on)
        self._take = [plan.right.columns.index(name) for name in plan.right_only]
        self._nulls: Row = (None,) * len(self._take)
        self._keep_unmatched = plan.keep_unmatched

    def step(self, *deltas: ZSet) -> ZSet:
        left_delta, right_delta = deltas
        left, right, take = self._left, self._right, self._take
        result = ZSet()

        had_match: dict[Row, bool] = {}
        for row, weight in left_delta.items():
            matches = right.get(left.key(row))
            for other, other_weight in matches.items():
                result.add(row + tuple(other[i] for i in take), weight * other_weight)
            if self._keep_unmatched and not matches:
                result.add(row + self._nulls, weight)
        left.update(left_delta)

        for row, weight in right_delta.items():
            key = right.key(row)
            if key is None:
                continue
            had_match.setdefault(key, bool(right.get(key)))
            extension = tuple(row[i] for i in take)
            for other, other_weight in left.get(key).items():
                result.add(other + extension, weight * other_weight)
        right.update(right_delta)

        if self._keep_unmatched:
            for key, had in had_match.items():
                has = bool(right.get(key))
                if had != has:
                    # Up to here the new left rows were joined to the old right side.
                    for row, weight in left.get(key).items():
                        result.add(row + self._nulls, -weight if has else weight)
        return result

    def save(self) -> Any:
        return [self._left.save(), self._right.save()]

    def load(self, state: Any) -> None:
        left, right = state
        self._left.load(left)
        self._right.load(right)

    def size(self) -> int:
        return self._left.size() + self._right.size()


class Extreme:
    """The lowest or highest of a bag of values that can also be taken out again.

    The heap may contain values that have since gone; they are dropped when they reach the top.
    """

    __slots__ = ("_counts", "_heap", "_highest")

    def __init__(self, highest: bool) -> None:
        self._highest = highest
        self._counts: Counter[Value] = Counter()
        self._heap: list[Any] = []

    def add(self, value: Value, weight: int) -> None:
        before = self._counts[value]
        self._counts[value] = before + weight
        if not self._counts[value]:
            del self._counts[value]
        elif before == 0:
            heapq.heappush(self._heap, Descending(value) if self._highest else value)
        # A value that comes and goes leaves a copy behind each time, so tidy up now and then.
        if len(self._heap) > 2 * len(self._counts) + 16:
            self._rebuild()

    def result(self) -> Value:
        while self._heap:
            top = self._heap[0]
            value = top.value if self._highest else top
            if value in self._counts:
                return value
            heapq.heappop(self._heap)
        return None

    def _rebuild(self) -> None:
        self._heap = [Descending(v) if self._highest else v for v in self._counts]
        heapq.heapify(self._heap)

    def save(self) -> Any:
        return [[value, count] for value, count in self._counts.items()]

    def load(self, state: Any) -> None:
        self._counts = Counter({value: count for value, count in state})
        self._rebuild()


class Total:
    """A sum that knows how many values went into it: the sum of no values is NULL, not 0."""

    __slots__ = ("_count", "_sum")

    def __init__(self) -> None:
        self._sum = 0
        self._count = 0

    def add(self, value: Any, weight: int) -> None:
        self._sum += value * weight
        self._count += weight

    def result(self) -> Value:
        return self._sum if self._count else None

    def save(self) -> Any:
        return [self._sum, self._count]

    def load(self, state: Any) -> None:
        self._sum, self._count = state


class Count:
    __slots__ = ("_count",)

    def __init__(self) -> None:
        self._count = 0

    def add(self, value: Any, weight: int) -> None:
        self._count += weight

    def result(self) -> Value:
        return self._count

    def save(self) -> Any:
        return self._count

    def load(self, state: Any) -> None:
        self._count = state


def _accumulator(measure: Aggregate) -> Extreme | Total | Count:
    match measure.function:
        case "count":
            return Count()
        case "sum":
            return Total()
        case function:
            return Extreme(highest=function == "max")


class GroupByOperator(Operator):
    """Takes the old line of each group it touches out of the result, and puts the new one in."""

    def __init__(self, plan: GroupBy) -> None:
        columns = plan.source.columns
        self._keys = [columns.index(name) for name in plan.keys]
        self._measures = [m for _, m in plan.measures]
        self._inputs = [columns.index(m.column) if m.column else None for m in self._measures]
        self._groups: dict[Row, tuple[Count, list[Extreme | Total | Count]]] = {}

    def step(self, *deltas: ZSet) -> ZSet:
        touched: dict[Row, Row | None] = {}
        for row, weight in deltas[0].items():
            key = tuple(row[i] for i in self._keys)
            group = self._groups.get(key)
            if key not in touched:
                touched[key] = self._line(key)
            if group is None:
                group = self._groups[key] = self._empty()
            rows, accumulators = group
            rows.add(None, weight)
            for index, accumulator in zip(self._inputs, accumulators, strict=True):
                if index is None:
                    accumulator.add(None, weight)
                elif row[index] is not None:
                    accumulator.add(row[index], weight)

        result = ZSet()
        for key, before in touched.items():
            if self._groups[key][0].result() == 0:
                del self._groups[key]
            after = self._line(key)
            if before != after:
                if before is not None:
                    result.add(before, -1)
                if after is not None:
                    result.add(after, 1)
        return result

    def _empty(self) -> tuple[Count, list[Extreme | Total | Count]]:
        return Count(), [_accumulator(m) for m in self._measures]

    def _line(self, key: Row) -> Row | None:
        group = self._groups.get(key)
        return None if group is None else key + tuple(a.result() for a in group[1])

    def save(self) -> Any:
        return [
            [list(key), rows.save(), [a.save() for a in accumulators]]
            for key, (rows, accumulators) in self._groups.items()
        ]

    def load(self, state: Any) -> None:
        self._groups = {}
        for key, count, saved in state:
            rows, accumulators = self._empty()
            rows.load(count)
            for accumulator, item in zip(accumulators, saved, strict=True):
                accumulator.load(item)
            self._groups[tuple(key)] = (rows, accumulators)

    def size(self) -> int:
        return len(self._groups)


class DistinctOperator(Operator):
    def __init__(self) -> None:
        self._seen = ZSet()

    def step(self, *deltas: ZSet) -> ZSet:
        result = ZSet()
        for row, weight in deltas[0].items():
            before = self._seen.weight(row) > 0
            self._seen.add(row, weight)
            after = self._seen.weight(row) > 0
            if before != after:
                result.add(row, 1 if after else -1)
        return result

    def save(self) -> Any:
        return [[list(row), weight] for row, weight in self._seen.items()]

    def load(self, state: Any) -> None:
        self._seen = ZSet((tuple(row), weight) for row, weight in state)

    def size(self) -> int:
        return len(self._seen)


@total_ordering
class Descending:
    """Turns an order round, for values that cannot simply be negated."""

    __slots__ = ("value",)

    def __init__(self, value: Any) -> None:
        self.value = value

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Descending) and self.value == other.value

    def __lt__(self, other: Descending) -> bool:
        return other.value < self.value

    __hash__ = None  # type: ignore[assignment]


class TopKOperator(Operator):
    """Keeps every partition sorted, because a row in the top can be withdrawn and the next one has
    to move up. Only the first rows are ever compared or sent on."""

    def __init__(self, plan: TopK) -> None:
        columns = plan.source.columns
        self._partition = [columns.index(name) for name in plan.per]
        self._order = [(columns.index(n), d == "desc") for n, d in plan.order]
        self._limit = plan.limit
        self._sorted: dict[Row, list[tuple[Any, Row]]] = {}

    def step(self, *deltas: ZSet) -> ZSet:
        before: dict[Row, list[Row]] = {}
        for row, weight in deltas[0].items():
            partition = tuple(row[i] for i in self._partition)
            entries = self._sorted.setdefault(partition, [])
            if partition not in before:
                before[partition] = self._top(partition)
            entry = (self._sort_key(row), row)
            for _ in range(weight):
                insort(entries, entry, key=_first)
            for _ in range(-weight):
                position = bisect_left(entries, entry[0], key=_first)
                if position == len(entries) or entries[position][1] != row:
                    raise StateError(f"asked to remove a row that is not there: {row}")
                del entries[position]

        result = ZSet()
        for partition, old in before.items():
            for row in old:
                result.add(row, -1)
            for row in self._top(partition):
                result.add(row, 1)
            if not self._sorted[partition]:
                del self._sorted[partition]
        return result

    def _sort_key(self, row: Row) -> tuple[Any, ...]:
        # NULLs last in both directions: the flag is compared before the value.
        return tuple(
            (1, 0) if row[i] is None else (0, Descending(row[i]) if down else row[i])
            for i, down in self._order
        )

    def _top(self, partition: Row) -> list[Row]:
        entries = self._sorted[partition][: self._limit]
        return [(*row, position) for position, (_, row) in enumerate(entries, start=1)]

    def save(self) -> Any:
        return [list(row) for entries in self._sorted.values() for _, row in entries]

    def load(self, state: Any) -> None:
        self._sorted = {}
        for saved in state:
            row = tuple(saved)
            partition = tuple(row[i] for i in self._partition)
            self._sorted.setdefault(partition, []).append((self._sort_key(row), row))
        for entries in self._sorted.values():
            entries.sort(key=_first)

    def size(self) -> int:
        return sum(len(entries) for entries in self._sorted.values())


def _first(entry: tuple[Any, Row]) -> Any:
    return entry[0]


_EMPTY = ZSet()


def build(plan: Plan) -> Operator:
    match plan:
        case Filter():
            return FilterOperator(plan)
        case Project():
            return ProjectOperator(plan)
        case Join():
            return JoinOperator(plan)
        case GroupBy():
            return GroupByOperator(plan)
        case Distinct():
            return DistinctOperator()
        case UnionAll():
            return UnionAllOperator()
        case TopK():
            return TopKOperator(plan)
        case _:
            raise StateError(f"no operator for {plan.label()}")
