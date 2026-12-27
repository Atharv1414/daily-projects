"""Z-sets: collections where every row has a whole-number weight.

A table is a Z-set of positive weights. A change is a Z-set too: +1 adds a row, -1 takes one away,
and an update is one of each. Because both are the same thing, a view can be written as a function
of changes, and applying a change is just addition.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator

Value = int | str | bool | None
Row = tuple[Value, ...]


class ZSet:
    __slots__ = ("_weights",)

    def __init__(self, items: Iterable[tuple[Row, int]] = ()) -> None:
        self._weights: dict[Row, int] = {}
        for row, weight in items:
            self.add(row, weight)

    def add(self, row: Row, weight: int = 1) -> None:
        """Adds a weight. A row whose weight comes to zero is forgotten."""
        total = self._weights.get(row, 0) + weight
        if total:
            self._weights[row] = total
        else:
            self._weights.pop(row, None)

    def update(self, other: ZSet) -> None:
        for row, weight in other.items():
            self.add(row, weight)

    def items(self) -> Iterable[tuple[Row, int]]:
        return self._weights.items()

    def weight(self, row: Row) -> int:
        return self._weights.get(row, 0)

    def is_table(self) -> bool:
        """True if this could be the contents of a table: nothing removed that was never there."""
        return all(weight > 0 for weight in self._weights.values())

    def __iter__(self) -> Iterator[Row]:
        return iter(self._weights)

    def __len__(self) -> int:
        return len(self._weights)

    def __bool__(self) -> bool:
        return bool(self._weights)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, ZSet) and self._weights == other._weights

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        return f"ZSet({self._weights!r})"
