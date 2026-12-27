"""Column expressions with two meanings: a Python function for the engine, and SQL for the check.

NULL follows SQL. It spreads through arithmetic and comparisons, and AND / OR use three values.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from live_marketplace_views.errors import PlanError
from live_marketplace_views.zset import Row, Value

Evaluator = Callable[[Row], Value]


def _divide(a: int, b: int) -> int | None:
    """Rounds towards zero like SQL. Python's ``//`` rounds down, which differs below zero."""
    if not b:
        return None
    quotient = abs(a) // abs(b)
    return quotient if (a < 0) == (b < 0) else -quotient


ARITHMETIC: dict[str, Callable[[int, int], int | None]] = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "//": _divide,
}
COMPARISON: dict[str, Callable[[Value, Value], bool]] = {
    "=": lambda a, b: a == b,
    "<>": lambda a, b: a != b,
    "<": lambda a, b: a < b,  # type: ignore[operator]
    "<=": lambda a, b: a <= b,  # type: ignore[operator]
    ">": lambda a, b: a > b,  # type: ignore[operator]
    ">=": lambda a, b: a >= b,  # type: ignore[operator]
}


class Expression:
    """Base class. ``==`` compares expressions; use :func:`eq` to compare columns."""

    def bind(self, columns: Sequence[str]) -> Evaluator:
        raise NotImplementedError

    def sql(self) -> str:
        raise NotImplementedError

    def __add__(self, other: Expression | int) -> Expression:
        return Binary("+", self, lift(other))

    def __sub__(self, other: Expression | int) -> Expression:
        return Binary("-", self, lift(other))

    def __mul__(self, other: Expression | int) -> Expression:
        return Binary("*", self, lift(other))

    def __floordiv__(self, other: Expression | int) -> Expression:
        """Whole-number division, rounded towards zero. Dividing by zero gives NULL."""
        return Binary("//", self, lift(other))

    def __lt__(self, other: Expression | Value) -> Expression:
        return Binary("<", self, lift(other))

    def __le__(self, other: Expression | Value) -> Expression:
        return Binary("<=", self, lift(other))

    def __gt__(self, other: Expression | Value) -> Expression:
        return Binary(">", self, lift(other))

    def __ge__(self, other: Expression | Value) -> Expression:
        return Binary(">=", self, lift(other))

    def __and__(self, other: Expression) -> Expression:
        return Logic("and", self, other)

    def __or__(self, other: Expression) -> Expression:
        return Logic("or", self, other)


@dataclass(frozen=True)
class Column(Expression):
    name: str

    def bind(self, columns: Sequence[str]) -> Evaluator:
        if self.name not in columns:
            raise PlanError(f"no column '{self.name}' among {', '.join(columns)}")
        index = list(columns).index(self.name)
        return lambda row: row[index]

    def sql(self) -> str:
        return f'"{self.name}"'


@dataclass(frozen=True)
class Literal(Expression):
    value: Value

    def bind(self, columns: Sequence[str]) -> Evaluator:
        value = self.value
        return lambda row: value

    def sql(self) -> str:
        if self.value is None:
            return "NULL"
        if isinstance(self.value, str):
            return "'" + self.value.replace("'", "''") + "'"
        return str(self.value).upper()


@dataclass(frozen=True)
class Binary(Expression):
    operator: str
    left: Expression
    right: Expression

    def bind(self, columns: Sequence[str]) -> Evaluator:
        left, right = self.left.bind(columns), self.right.bind(columns)
        apply = ARITHMETIC.get(self.operator) or COMPARISON[self.operator]

        def evaluate(row: Row) -> Value:
            a, b = left(row), right(row)
            return None if a is None or b is None else apply(a, b)  # type: ignore[arg-type]

        return evaluate

    def sql(self) -> str:
        right = self.right.sql()
        if self.operator == "//":
            # Whether dividing by zero is NULL or an error depends on the DuckDB version.
            right = f"nullif({right}, 0)"
        return f"({self.left.sql()} {self.operator} {right})"


@dataclass(frozen=True)
class Logic(Expression):
    operator: str
    left: Expression
    right: Expression

    def bind(self, columns: Sequence[str]) -> Evaluator:
        left, right = self.left.bind(columns), self.right.bind(columns)
        # The value that settles the answer whatever the other side is, NULL included.
        decisive = self.operator == "or"

        def evaluate(row: Row) -> Value:
            a, b = left(row), right(row)
            if a is decisive or b is decisive:
                return decisive
            return None if a is None or b is None else not decisive

        return evaluate

    def sql(self) -> str:
        return f"({self.left.sql()} {self.operator} {self.right.sql()})"


@dataclass(frozen=True)
class IfNull(Expression):
    inner: Expression
    fallback: Expression

    def bind(self, columns: Sequence[str]) -> Evaluator:
        inner, fallback = self.inner.bind(columns), self.fallback.bind(columns)

        def evaluate(row: Row) -> Value:
            value = inner(row)
            return fallback(row) if value is None else value

        return evaluate

    def sql(self) -> str:
        return f"coalesce({self.inner.sql()}, {self.fallback.sql()})"


def lift(value: Expression | Value) -> Expression:
    return value if isinstance(value, Expression) else Literal(value)


def col(name: str) -> Column:
    return Column(name)


def eq(left: Expression, right: Expression | Value) -> Expression:
    return Binary("=", left, lift(right))


def ne(left: Expression, right: Expression | Value) -> Expression:
    return Binary("<>", left, lift(right))


def if_null(inner: Expression, fallback: Expression | Value) -> Expression:
    return IfNull(inner, lift(fallback))
