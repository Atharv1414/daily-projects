"""Runs the model's programs without giving them Python.

A program is parsed with `ast` and walked by this interpreter, which only knows the handful of
things listed here. There is no `exec`, no import, no attribute access except a list of harmless
methods, and no name that wasn't put there on purpose. What isn't listed doesn't exist, so a new
Python feature can't open a hole. Every step, every lookup and every large value is counted.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from .privacy import Private, holds_private, withhold
from .tools import TOOLS, Desk, ToolError

MOST_SOURCE = 8_000
MOST_STEPS = 2_000_000
MOST_ITEMS = 200_000
MOST_TEXT = 200_000
MOST_DEPTH = 40
MOST_BITS = 256
MOST_OUTPUT = 4_000
MOST_WEIGHT = 1_000_000
CONTAINERS = (list, tuple, dict, set)


class ProgramError(Exception):
    """The program did something wrong or something it may not do."""

    def __init__(self, message: str, line: int | None = None) -> None:
        super().__init__(f"line {line}: {message}" if line else message)
        self.line = line


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Return(Exception):
    def __init__(self, value: Any) -> None:
        self.value = value


BINARY: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.BitOr: operator.or_,
    ast.BitAnd: operator.and_,
}
COMPARE: dict[type, Callable[[Any, Any], Any]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
}
METHODS: dict[type, frozenset[str]] = {
    list: frozenset({"append", "extend", "sort", "index", "count", "pop"}),
    dict: frozenset({"get", "items", "keys", "values", "setdefault", "update", "pop"}),
    set: frozenset({"add", "update", "union", "intersection", "difference", "discard"}),
    str: frozenset({"startswith", "endswith", "lower", "upper", "split", "strip", "join",
                    "replace"}),
}  # fmt: skip


@dataclass(eq=False)
class Function:
    """A function or lambda written by the program."""

    sandbox: Sandbox
    args: ast.arguments
    body: list[ast.stmt] | ast.expr
    scope: Scope

    def __call__(self, *given: Any, **named: Any) -> Any:
        return self.sandbox.enter(self, given, named)


class Scope:
    __slots__ = ("outer", "values")

    def __init__(self, outer: Scope | None = None) -> None:
        self.values: dict[str, Any] = {}
        self.outer = outer

    def find(self, name: str) -> Any:
        scope: Scope | None = self
        while scope is not None:
            if name in scope.values:
                return scope.values[name]
            scope = scope.outer
        raise KeyError(name)


@dataclass(frozen=True)
class Outcome:
    output: str
    error: str | None
    steps: int
    withheld: int
    answer: dict[str, Any] | None = None

    @property
    def shown(self) -> str:
        """What the model sees."""
        parts = [self.output] if self.output else []
        if self.withheld:
            parts.append(f"({self.withheld} personal details were withheld)")
        if self.error:
            parts.append(f"ERROR {self.error}")
        return "\n".join(parts) or "(the program printed nothing)"


@dataclass
class Sandbox:
    """One conversation's interpreter. Top-level variables are kept from one program to the next."""

    desk: Desk
    most_steps: int = MOST_STEPS
    names: Scope = field(default_factory=Scope)
    _steps: int = 0
    _depth: int = 0
    _lines: list[str] = field(default_factory=list)
    _withheld: int = 0
    _answer: dict[str, Any] | None = None
    _line: int = 0

    def __post_init__(self) -> None:
        self._builtins: dict[str, Any] = {
            "print": self._print,
            "answer": self._give_answer,
            "sum": self._sum,
            "round": self._round,
            "range": self._range,
            "enumerate": self._list(enumerate),
            "zip": self._list(zip),
            "int": self._number(int),
            "float": self._number(float),
        }
        for plain in (len, min, max, abs, any, all, sorted, list, dict, set, tuple, str, bool):
            self._builtins[plain.__name__] = plain
        for name in TOOLS:
            self._builtins[name] = self._tool(name)

    # Running

    def run(self, source: str) -> Outcome:
        self._steps, self._depth, self._lines, self._withheld = 0, 0, [], 0
        self._answer, self._line = None, 0
        error = None
        try:
            if len(source) > MOST_SOURCE:
                raise ProgramError(f"programs may be up to {MOST_SOURCE} characters")
            try:
                tree = ast.parse(source)
            except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
                raise ProgramError(
                    f"not valid Python: {exc.__class__.__name__}", getattr(exc, "lineno", None)
                ) from None
            self._block(tree.body, self.names)
        except ProgramError as exc:
            error = str(exc)
        except (_Break, _Continue, _Return):
            error = f"line {self._line}: break, continue or return in the wrong place"
        except ToolError as exc:
            error = f"line {self._line}: {exc}"
        except RecursionError:
            error = f"line {self._line}: too deeply nested"
        except (
            TypeError,
            ValueError,
            KeyError,
            IndexError,
            ZeroDivisionError,
            AttributeError,
            OverflowError,
            RuntimeError,
        ) as exc:
            # A message can quote the value that caused it, and the value may be personal.
            error = f"line {self._line}: {exc.__class__.__name__}"
            if isinstance(exc, KeyError) and exc.args and not holds_private(exc.args[0]):
                error += f": {str(exc.args[0])[:60]!r}"
        output = "\n".join(self._lines)
        if len(output) > MOST_OUTPUT:
            output = output[:MOST_OUTPUT] + "\n(cut off: print totals, not every row)"
        return Outcome(output, error, self._steps, self._withheld, None if error else self._answer)

    def _tick(self, node: ast.AST) -> None:
        self._line = getattr(node, "lineno", self._line)
        self._steps += 1
        if self._steps > self.most_steps:
            raise ProgramError("the program ran for too long", self._line)

    def _sized(self, value: Any) -> Any:
        """Stops a value before it can fill the memory."""
        if isinstance(value, bool) or value is None:
            return value
        if isinstance(value, int) and value.bit_length() > MOST_BITS:
            raise ProgramError("that number is too large", self._line)
        if isinstance(value, str) and len(value) > MOST_TEXT:
            raise ProgramError("that text is too long", self._line)
        if isinstance(value, list | tuple | dict | set) and len(value) > MOST_ITEMS:
            raise ProgramError("that collection is too large", self._line)
        return value

    def _weigh(self, *values: Any) -> None:
        """Refuses nested values that are small to hold and enormous to walk.

        `a = [a, a]` forty times over takes no memory, but printing, comparing or hashing it would
        visit a million million items inside one Python operation, where no step is counted.
        """
        waiting = [v for v in values if isinstance(v, CONTAINERS)]
        weight = 0
        while waiting:
            holder = waiting.pop()
            weight += len(holder) + 1
            if weight > MOST_WEIGHT:
                raise ProgramError("that is nested too heavily", self._line)
            inside = [*holder.keys(), *holder.values()] if isinstance(holder, dict) else holder
            waiting.extend(v for v in inside if isinstance(v, CONTAINERS))
        self._steps += weight // 10

    # What programs can call

    def _tool(self, name: str) -> Callable[..., Any]:
        order = list(TOOLS[name].args.model_fields)

        def call(*given: Any, **named: Any) -> Any:
            if len(given) > len(order):
                raise ProgramError(f"{name} takes at most {len(order)} arguments", self._line)
            arguments = dict(zip(order, given, strict=False)) | named
            return self.desk.call(name, arguments)

        return call

    def _print(self, *values: Any) -> None:
        self._weigh(*values)
        shown = []
        for value in values:
            safe, count = withhold(value)
            self._withheld += count
            shown.append(safe if isinstance(safe, str) else _show(safe))
        line = " ".join(shown)
        if sum(map(len, self._lines)) <= MOST_OUTPUT:
            self._lines.append(line)

    def _give_answer(self, summary: str, **figures: Any) -> None:
        if holds_private(summary):
            raise ProgramError("the summary may not contain personal details", self._line)
        self._weigh(figures)
        safe, count = withhold(figures)
        self._withheld += count
        self._answer = {"summary": summary, "figures": safe}

    def _sum(self, values: Any) -> Any:
        """Numbers only: adding lists together this way copies them again and again."""
        numbers = list(values)
        if not all(isinstance(n, int | float) for n in numbers):
            raise ProgramError("sum is for numbers", self._line)
        return sum(numbers)

    def _round(self, value: float, digits: int = 0) -> Any:
        if not isinstance(digits, int) or not -9 <= digits <= 9:
            raise ProgramError("round takes up to 9 digits", self._line)
        return round(value, digits) if digits else round(value)

    def _range(self, *args: int) -> range:
        made = range(*args)
        if len(made) > MOST_ITEMS:
            raise ProgramError("that range is too long", self._line)
        return made

    @staticmethod
    def _list(make: Callable[..., Any]) -> Callable[..., list]:
        return lambda *args, **named: list(make(*args, **named))

    def _number(self, kind: type) -> Callable[..., Any]:
        def convert(value: Any = 0) -> Any:
            if isinstance(value, Private):
                raise ProgramError(
                    "personal details can be compared but not turned into numbers", self._line
                )
            return kind(value)

        return convert

    # Statements

    def _block(self, body: list[ast.stmt], scope: Scope) -> None:
        for statement in body:
            self._do(statement, scope)

    def _do(self, node: ast.stmt, scope: Scope) -> None:
        self._tick(node)
        match node:
            case ast.Expr(value=value):
                self._eval(value, scope)
            case ast.Assign(targets=targets, value=value):
                result = self._eval(value, scope)
                for target in targets:
                    self._assign(target, result, scope)
            case ast.AugAssign(target=target, op=op, value=value):
                before = self._eval(_loaded(target), scope)
                self._assign(target, self._binary(op, before, self._eval(value, scope)), scope)
            case ast.If(test=test, body=body, orelse=orelse):
                self._block(body if self._eval(test, scope) else orelse, scope)
            case ast.For(target=target, iter=source, body=body, orelse=[]):
                for item in self._each(self._eval(source, scope)):
                    self._tick(node)
                    self._assign(target, item, scope)
                    try:
                        self._block(body, scope)
                    except _Break:
                        break
                    except _Continue:
                        continue
            case ast.While(test=test, body=body, orelse=[]):
                while self._eval(test, scope):
                    self._tick(node)
                    try:
                        self._block(body, scope)
                    except _Break:
                        break
                    except _Continue:
                        continue
            case ast.FunctionDef(name=name, args=args, body=body, decorator_list=[]):
                self._put(name, Function(self, self._plain(args), body, scope), scope)
            case ast.Return(value=value):
                raise _Return(self._eval(value, scope) if value else None)
            case ast.Break():
                raise _Break
            case ast.Continue():
                raise _Continue
            case ast.Pass():
                return
            case _:
                raise ProgramError(f"{node.__class__.__name__} is not available here", node.lineno)

    def _put(self, name: str, value: Any, scope: Scope) -> None:
        if name in self._builtins:
            raise ProgramError(f"{name} is already taken", self._line)
        scope.values[name] = value

    def _assign(self, target: ast.expr, value: Any, scope: Scope) -> None:
        match target:
            case ast.Name(id=name):
                self._put(name, value, scope)
            case ast.Tuple(elts=parts) | ast.List(elts=parts):
                items = list(self._each(value))
                if len(items) != len(parts) or any(isinstance(p, ast.Starred) for p in parts):
                    raise ProgramError(
                        f"cannot unpack {len(items)} values into {len(parts)} names", self._line
                    )
                for part, item in zip(parts, items, strict=True):
                    self._assign(part, item, scope)
            case ast.Subscript(value=owner, slice=index) if not isinstance(index, ast.Slice):
                holder = self._eval(owner, scope)
                if not isinstance(holder, list | dict):
                    raise ProgramError("only lists and dictionaries can be changed", self._line)
                holder[self._key(index, scope)] = value
                self._sized(holder)
            case _:
                raise ProgramError("cannot assign to that", self._line)

    # Expressions

    def _eval(self, node: ast.expr, scope: Scope) -> Any:
        self._tick(node)
        return self._sized(self._value(node, scope))

    def _value(self, node: ast.expr, scope: Scope) -> Any:
        match node:
            case ast.Constant(value=value) if isinstance(value, str | int | float | None):
                return value
            case ast.Name(id=name):
                try:
                    return scope.find(name)
                except KeyError:
                    if name in self._builtins:
                        return self._builtins[name]
                raise ProgramError(f"there is nothing called {name}", node.lineno)
            case ast.List(elts=parts):
                return [self._eval(p, scope) for p in parts]
            case ast.Tuple(elts=parts):
                return tuple(self._eval(p, scope) for p in parts)
            case ast.Set(elts=parts):
                return {self._key(p, scope) for p in parts}
            case ast.Dict(keys=keys, values=values) if all(keys):
                return {
                    self._key(k, scope): self._eval(v, scope)
                    for k, v in zip(keys, values, strict=True)
                    if k
                }
            case ast.BinOp(left=left, op=op, right=right):
                return self._binary(op, self._eval(left, scope), self._eval(right, scope))
            case ast.UnaryOp(op=op, operand=operand):
                value = self._eval(operand, scope)
                if isinstance(op, ast.Not):
                    return not value
                if isinstance(op, ast.USub):
                    return -value
                raise ProgramError("that operator is not available", node.lineno)
            case ast.BoolOp(op=op, values=values):
                result: Any = None
                for part in values:
                    result = self._eval(part, scope)
                    if bool(result) != isinstance(op, ast.And):
                        return result
                return result
            case ast.Compare(left=left, ops=ops, comparators=others):
                before = self._eval(left, scope)
                for op, other in zip(ops, others, strict=True):
                    after = self._eval(other, scope)
                    self._weigh(before, after)
                    if not COMPARE[type(op)](before, after):
                        return False
                    before = after
                return True
            case ast.IfExp(test=test, body=body, orelse=orelse):
                return self._eval(body if self._eval(test, scope) else orelse, scope)
            case ast.Subscript(value=owner, slice=index):
                holder = self._eval(owner, scope)
                if not isinstance(holder, list | tuple | dict | str | range):
                    raise ProgramError("that cannot be indexed", node.lineno)
                if isinstance(index, ast.Slice):
                    ends = [
                        self._eval(e, scope) if e else None
                        for e in (index.lower, index.upper, index.step)
                    ]
                    taken = holder[slice(*ends)]
                else:
                    taken = holder[self._key(index, scope)]
                # A list's items carry their own marks. A letter of a name needs the name's.
                return _keep_mark(taken, holder) if isinstance(holder, str) else taken
            case ast.Call(func=func, args=args, keywords=keywords):
                return self._call(node, func, args, keywords, scope)
            case ast.Lambda(args=args, body=body):
                return Function(self, self._plain(args), body, scope)
            case ast.JoinedStr(values=parts):
                pieces = [self._eval(p, scope) for p in parts]
                return _keep_mark("".join(pieces), pieces)
            case ast.FormattedValue(value=value, conversion=-1, format_spec=spec):
                inner = self._eval(value, scope)
                how = self._eval(spec, scope) if spec else ""
                if sum(c.isdigit() for c in how) > 3:
                    raise ProgramError("that format is too wide", node.lineno)
                self._weigh(inner)
                if not isinstance(inner, str | int | float):
                    return _keep_mark(str(withhold(inner)[0]), inner)
                return _keep_mark(format(inner, how), inner)
            case (
                ast.ListComp(elt=elt, generators=generators)
                | ast.GeneratorExp(elt=elt, generators=generators)
            ):
                out: list[Any] = []
                for inner_scope in self._loops(generators, Scope(scope)):
                    out.append(self._eval(elt, inner_scope))
                    self._sized(out)
                return out
            case ast.SetComp(elt=elt, generators=generators):
                return {self._key(elt, s) for s in self._loops(generators, Scope(scope))}
            case ast.DictComp(key=key, value=value, generators=generators):
                return {
                    self._key(key, s): self._eval(value, s)
                    for s in self._loops(generators, Scope(scope))
                }
            case _:
                raise ProgramError(f"{node.__class__.__name__} is not available here", node.lineno)

    def _key(self, node: ast.expr, scope: Scope) -> Any:
        value = self._eval(node, scope)
        self._weigh(value)
        return value

    def _loops(self, generators: list[ast.comprehension], scope: Scope) -> Iterator[Scope]:
        if not generators:
            yield scope
            return
        first, rest = generators[0], generators[1:]
        for item in self._each(self._eval(first.iter, scope)):
            self._assign(first.target, item, scope)
            if all(self._eval(test, scope) for test in first.ifs):
                yield from self._loops(rest, scope)

    def _each(self, value: Any) -> Iterator[Any]:
        if isinstance(value, str):
            yield from (_keep_mark(c, value) for c in value)
        elif isinstance(value, list):
            # A list that grows while it is looped over would otherwise only stop at the step limit.
            yield from list(value)
        else:
            yield from value

    def _binary(self, op: ast.operator, left: Any, right: Any) -> Any:
        if type(op) not in BINARY:
            raise ProgramError("that operator is not available", self._line)
        if isinstance(op, ast.Mod) and isinstance(left, str):
            raise ProgramError("use an f-string instead of %", self._line)
        if isinstance(op, ast.Mult):
            for a, b in ((left, right), (right, left)):
                if (
                    isinstance(a, str | list | tuple)
                    and isinstance(b, int)
                    and len(a) * b > MOST_TEXT
                ):
                    raise ProgramError("that would be too long", self._line)
        return _keep_mark(BINARY[type(op)](left, right), (left, right))

    def _call(
        self,
        node: ast.Call,
        func: ast.expr,
        args: list[ast.expr],
        keywords: list[ast.keyword],
        scope: Scope,
    ) -> Any:
        if any(isinstance(a, ast.Starred) for a in args) or any(k.arg is None for k in keywords):
            raise ProgramError("* and ** are not available in calls", node.lineno)
        given = [self._eval(a, scope) for a in args]
        named = {k.arg: self._eval(k.value, scope) for k in keywords if k.arg}
        if isinstance(func, ast.Attribute):
            owner = self._eval(func.value, scope)
            kind = str if isinstance(owner, str) else type(owner)
            if func.attr not in METHODS.get(kind, ()):
                raise ProgramError(f"{func.attr} is not available on {_kind(owner)}", node.lineno)
            self._line = node.lineno
            if (
                func.attr == "replace"
                and len(given) == 2
                and isinstance(given[1], str)
                and len(given[1]) * (len(owner) + 1) > MOST_TEXT
            ):
                raise ProgramError("that text would be too long", node.lineno)
            if func.attr == "join" and given:
                given[0] = list(self._each(given[0]))
                if sum(len(str(p)) + len(owner) for p in given[0]) > MOST_TEXT:
                    raise ProgramError("that text would be too long", node.lineno)
            self._weigh(*given, owner if func.attr in ("index", "count", "sort") else None)
            result = getattr(owner, func.attr)(*given, **named)
            self._sized(owner)
            if kind is dict and func.attr in ("items", "keys", "values"):
                result = list(result)
            return _keep_mark(result, (owner, *given)) if kind is str else result
        target = self._eval(func, scope)
        allowed = isinstance(target, Function) or any(target is b for b in self._builtins.values())
        if not allowed:
            raise ProgramError("that cannot be called", node.lineno)
        self._line = node.lineno
        if not isinstance(target, Function):
            self._weigh(*given)
            if target is str and given and isinstance(given[0], CONTAINERS):
                return str(withhold(given[0])[0])
        result = target(*given, **named)
        return _keep_mark(result, given) if isinstance(result, str) else result

    def _plain(self, args: ast.arguments) -> ast.arguments:
        if args.vararg or args.kwarg or args.kwonlyargs or args.posonlyargs or args.defaults:
            raise ProgramError("functions may only have simple arguments", self._line)
        return args

    def enter(self, function: Function, given: tuple[Any, ...], named: dict[str, Any]) -> Any:
        names = [a.arg for a in function.args.args]
        values = dict(zip(names, given, strict=False)) | named
        if len(given) + len(named) != len(names) or set(values) != set(names):
            raise ProgramError(f"expected {len(names)} arguments", self._line)
        self._depth += 1
        if self._depth > MOST_DEPTH:
            raise ProgramError("functions call each other too deeply", self._line)
        scope = Scope(function.scope)
        for name, value in values.items():
            self._put(name, value, scope)
        try:
            if isinstance(function.body, list):
                self._block(function.body, scope)
                return None
            return self._eval(function.body, scope)
        except _Return as done:
            return done.value
        finally:
            self._depth -= 1


def _keep_mark(result: Any, sources: Any) -> Any:
    """Text made from personal text is personal too."""
    if isinstance(result, str) and not isinstance(result, Private):
        return Private(result) if _touches(sources) else result
    if isinstance(result, list) and _touches(sources):
        return [Private(r) if isinstance(r, str) else r for r in result]
    return result


def _touches(sources: Any) -> bool:
    """Whether any direct ingredient is private text. Looks one level down, as a call's
    arguments or an f-string's pieces are; a value taken out of a record keeps its own mark."""
    if isinstance(sources, Private):
        return True
    if isinstance(sources, tuple | list):
        return any(
            isinstance(s, Private)
            or (isinstance(s, tuple | list) and any(isinstance(x, Private) for x in s))
            for s in sources
        )
    return False


def _loaded(target: ast.expr) -> ast.expr:
    """The same place, read instead of written."""
    match target:
        case ast.Name(id=name):
            return ast.copy_location(ast.Name(name, ast.Load()), target)
        case ast.Subscript(value=value, slice=index):
            return ast.copy_location(ast.Subscript(value, index, ast.Load()), target)
    raise ProgramError("cannot assign to that", getattr(target, "lineno", None))


def _kind(value: Any) -> str:
    return "text" if isinstance(value, str) else f"a {type(value).__name__}"


def _show(value: Any) -> str:
    return "function" if callable(value) else str(value)
