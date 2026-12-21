"""The language plans are written in: a small, harmless subset of Python.

Parsing is Python's own `ast`; everything not listed here is refused before anything runs. There is
no import, no function definition, no `while`, and no way to reach an attribute Python added.
"""

from __future__ import annotations

import ast

from .errors import PlanError

MAX_LENGTH = 6000
STATEMENTS = (ast.Assign, ast.Expr, ast.If, ast.For, ast.Pass)
EXPRESSIONS = (
    ast.Name,
    ast.Constant,
    ast.Attribute,
    ast.Subscript,
    ast.Call,
    ast.keyword,
    ast.List,
    ast.JoinedStr,
    ast.FormattedValue,
    ast.BinOp,
    ast.BoolOp,
    ast.UnaryOp,
    ast.Compare,
    ast.IfExp,
)
OPERATORS = (
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.And,
    ast.Or,
    ast.Not,
    ast.USub,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.In,
    ast.NotIn,
    ast.Load,
    ast.Store,
)
ALLOWED = (ast.Module, *STATEMENTS, *EXPRESSIONS, *OPERATORS)
CONSTANTS = (str, int, bool, type(None))


def parse(source: str) -> ast.Module:
    """Checks a whole plan. A bad line 9 stops line 1 from running."""
    if len(source) > MAX_LENGTH:
        raise PlanError(f"the plan is longer than {MAX_LENGTH} characters")
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise PlanError("the plan is not valid Python") from None
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if not isinstance(node, ALLOWED):
            raise PlanError(f"line {line}: {type(node).__name__} is not part of the plan language")
        if isinstance(node, ast.Constant) and not isinstance(node.value, CONSTANTS):
            raise PlanError(f"line {line}: only text, whole numbers, True, False and None")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise PlanError(f"line {line}: call tools by name")
            if any(k.arg is None for k in node.keywords):
                raise PlanError(f"line {line}: write every argument out")
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise PlanError(f"line {line}: names cannot start with an underscore")
        if isinstance(node, ast.FormattedValue) and (node.format_spec or node.conversion != -1):
            raise PlanError(f"line {line}: use money() to format amounts")
        if isinstance(node, ast.Assign) and not (
            len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
        ):
            raise PlanError(f"line {line}: assign to one name at a time")
        if isinstance(node, ast.For) and (node.orelse or not isinstance(node.target, ast.Name)):
            raise PlanError(f"line {line}: loop with one name and no else")
        if isinstance(node, ast.Compare) and len(node.ops) != 1:
            raise PlanError(f"line {line}: compare two things at a time")
    return tree


def assigned(body: list[ast.stmt]) -> set[str]:
    """Every name a block might set, including in blocks inside it."""
    names = {
        n.id
        for s in body
        for n in ast.walk(s)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    }
    return names
