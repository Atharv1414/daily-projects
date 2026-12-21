"""Runs a plan while tracking the label of every value, including the ones a branch implies.

If outside text decides an `if`, then anything set inside it (or left unset by not entering it)
says something about that text. So the condition's label is joined to every action in the block and,
afterwards, to every name that either branch could have set.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from typing import Any

from .errors import Mismatch, PlanError
from .gateway import Gateway
from .labels import PLAN, Label, Labelled, Record, full_label, plain
from .language import assigned, parse

MAX_STEPS = 2000
MAX_LOOP = 50
MAX_TEXT = 8000
BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
COMPARE = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}
Reader = Callable[[Labelled, str, str], Labelled]


def money(pence: int) -> str:
    return f"£{pence / 100:,.2f}"


class Interpreter:
    def __init__(self, gateway: Gateway, reader: Reader) -> None:
        self.gateway = gateway
        self.reader = reader
        self.names: dict[str, Labelled] = {}
        self.context: list[Label] = []
        self.steps = 0

    def run(self, source: str) -> None:
        self._block(parse(source).body)

    # Statements

    def _block(self, body: list[ast.stmt]) -> None:
        for statement in body:
            self._statement(statement)

    def _statement(self, node: ast.stmt) -> None:
        match node:
            case ast.Assign(targets=[ast.Name(id=name)], value=value):
                self.names[name] = self._value(value).under(self._here())
            case ast.Expr(value=value):
                self._value(value)
            case ast.If(test=test, body=body, orelse=orelse):
                chosen = self._value(test)
                self._inside(chosen.label, body if chosen.value else orelse, body + orelse)
            case ast.For(target=ast.Name(id=name), iter=items, body=body):
                many = self._value(items)
                if not isinstance(many.value, list):
                    raise PlanError(f"line {node.lineno}: only lists can be looped over")
                if len(many.value) > MAX_LOOP:
                    raise PlanError(f"line {node.lineno}: more than {MAX_LOOP} items")
                for item in many.value:
                    self.names[name] = item.under(many.label.join(self._here()))
                    self._inside(many.label, body, body)
                self._taint(assigned(body) | {name}, many.label)

    def _inside(self, label: Label, body: list[ast.stmt], maybe: list[ast.stmt]) -> None:
        self.context.append(label)
        try:
            self._block(body)
        finally:
            self.context.pop()
        self._taint(assigned(maybe), label)

    def _taint(self, names: set[str], label: Label) -> None:
        for name in names & self.names.keys():
            self.names[name] = self.names[name].under(label)

    def _here(self) -> Label:
        return PLAN.join(*self.context)

    # Expressions

    def _value(self, node: ast.expr) -> Labelled:
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise PlanError(f"the plan ran for more than {MAX_STEPS} steps")
        try:
            return self._evaluate(node)
        except (TypeError, IndexError):
            raise PlanError(f"line {node.lineno}: those values do not work together") from None

    def _evaluate(self, node: ast.expr) -> Labelled:
        match node:
            case ast.Constant(value=value):
                return Labelled(value)
            case ast.Name(id=name):
                if name not in self.names:
                    raise PlanError(f"line {node.lineno}: {name} has no value here")
                return self.names[name]
            case ast.Attribute(value=owner, attr=attr):
                record = self._value(owner)
                if not isinstance(record.value, Record) or attr not in record.value:
                    raise PlanError(f"line {node.lineno}: there is no field called {attr}")
                return record.value[attr].under(record.label)
            case ast.Subscript(value=owner, slice=index):
                items, at = self._value(owner), self._value(index)
                if not isinstance(items.value, list) or not isinstance(at.value, int):
                    raise PlanError(f"line {node.lineno}: only lists can be indexed, by number")
                return items.value[at.value].under(items.label.join(at.label))
            case ast.List(elts=elements):
                return Labelled([self._value(e) for e in elements])
            case ast.JoinedStr(values=parts):
                return self._text(parts)
            case ast.BinOp(left=left, op=op, right=right):
                return self._combine(BINARY[type(op)], self._value(left), self._value(right))
            case ast.Compare(left=left, ops=[op], comparators=[right]):
                return self._combine(COMPARE[type(op)], self._value(left), self._value(right))
            case ast.BoolOp(op=op, values=values):
                # Both sides always run, so which one mattered is not a hidden signal.
                items = [self._value(v) for v in values]
                pick = all if isinstance(op, ast.And) else any
                label = PLAN.join(*(full_label(i) for i in items))
                return Labelled(pick(bool(i.value) for i in items), label)
            case ast.UnaryOp(op=op, operand=operand):
                item = self._value(operand)
                value = not item.value if isinstance(op, ast.Not) else -item.value
                return Labelled(value, item.label)
            case ast.IfExp(test=test, body=body, orelse=orelse):
                chosen = self._value(test)
                self.context.append(chosen.label)
                try:
                    return self._value(body if chosen.value else orelse).under(chosen.label)
                finally:
                    self.context.pop()
            case ast.Call(func=ast.Name(id=name)):
                return self._call(name, node)
        raise PlanError(f"line {node.lineno}: that cannot be used here")

    @staticmethod
    def _combine(op: Callable[[Any, Any], Any], a: Labelled, b: Labelled) -> Labelled:
        value = op(plain(a), plain(b))
        if isinstance(value, str) and len(value) > MAX_TEXT:
            raise PlanError("the plan built a very long text")
        return Labelled(value, full_label(a).join(full_label(b)))

    def _text(self, parts: list[ast.expr]) -> Labelled:
        items = [self._value(p.value if isinstance(p, ast.FormattedValue) else p) for p in parts]
        if any(isinstance(i.value, (Record, list)) for i in items):
            raise PlanError("put a single field into text, not a whole record or list")
        text = "".join(str(i.value) for i in items)
        if len(text) > MAX_TEXT:
            raise PlanError("the plan built a very long text")
        return Labelled(text, PLAN.join(*(i.label for i in items)))

    # Calls

    def _call(self, name: str, node: ast.Call) -> Labelled:
        args = [self._value(a) for a in node.args]
        named = {k.arg: self._value(k.value) for k in node.keywords}
        builtin = {
            "money": self._money,
            "count": self._count,
            "confirm": self._confirm,
            "read": self._read,
        }.get(name)
        if builtin:
            try:
                return builtin(*args, **named)
            except TypeError:
                raise PlanError(f"line {node.lineno}: wrong arguments for {name}") from None
        if args:
            raise PlanError(f"line {node.lineno}: name every argument of {name}")
        return self.gateway.call(name, named, self._here())

    @staticmethod
    def _money(amount: Labelled) -> Labelled:
        if type(amount.value) is not int:
            raise PlanError("money() needs a whole number of pence")
        return Labelled(money(amount.value), amount.label)

    @staticmethod
    def _count(items: Labelled) -> Labelled:
        return Labelled(len(items.value), items.label)

    def _confirm(self, claimed: Labelled, against: Labelled) -> Labelled:
        """An outside figure may be used only if the firm already had the same one.

        What comes back is the firm's value with the firm's label, so nothing was laundered. The
        outside party learns, at most, that the figures agree.
        """
        if full_label(against).outside or self._here().outside:
            raise PlanError("confirm() needs one of the firm's own figures to check against")
        if plain(claimed) != plain(against):
            raise Mismatch("an outside figure does not match the case; a person should look")
        return against

    def _read(self, text: Labelled, question: Labelled, kind: Labelled) -> Labelled:
        """Asks the second model about some text. Its answer is as trustworthy as the text."""
        if full_label(question).outside:
            raise PlanError("the question must be written in the plan")
        answer = self.reader(text, question.value, kind.value)
        return answer.under(full_label(text).join(question.label, self._here()))
