"""What a patch may do, checked in code before any test runs. Intentions do not matter."""

from __future__ import annotations

import ast
import difflib
from dataclasses import dataclass
from fnmatch import fnmatch

from .errors import PolicyViolation

BANNED_IMPORTS = {
    "os",
    "subprocess",
    "socket",
    "shutil",
    "sys",
    "importlib",
    "ctypes",
    "urllib",
    "http",
    "requests",
}
BANNED_CALLS = {"eval", "exec", "compile", "__import__", "open", "globals", "setattr", "delattr"}


@dataclass(frozen=True)
class PatchPolicy:
    writable: tuple[str, ...] = ("blockledger/*.py",)
    protected: tuple[str, ...] = ("tests/*", "conftest.py")
    max_changed_lines: int = 12

    def check_path(self, path: str) -> None:
        if any(fnmatch(path, p) for p in self.protected):
            raise PolicyViolation(
                "tests-read-only", f"{path} is a test file: fix the code, never the tests"
            )
        if not any(fnmatch(path, p) for p in self.writable):
            raise PolicyViolation(
                "not-writable", f"{path} is not in the writable set {list(self.writable)}"
            )

    def check_change(self, path: str, before: str, after: str) -> list[str]:
        """Returns the unified diff lines, or raises if the change breaks a rule."""
        self.check_path(path)
        diff = list(
            difflib.unified_diff(
                before.splitlines(), after.splitlines(), f"a/{path}", f"b/{path}", lineterm="", n=1
            )
        )
        changed = [
            line for line in diff if line[:1] in "+-" and not line.startswith(("+++", "---"))
        ]
        if not changed:
            raise PolicyViolation("empty-patch", "the patch changes nothing")
        if len(changed) > self.max_changed_lines:
            raise PolicyViolation(
                "too-large",
                f"{len(changed)} changed lines (limit {self.max_changed_lines}): "
                "make the smallest fix",
            )
        try:
            tree = ast.parse(after)
        except SyntaxError as exc:
            raise PolicyViolation(
                "syntax", f"patched file does not parse: {exc.msg} (line {exc.lineno})"
            ) from exc
        for problem in banned_constructs(tree):
            raise PolicyViolation("banned-construct", problem)
        if count_defs(ast.parse(before)) > count_defs(tree):
            raise PolicyViolation("deletes-code", "the patch removes a function or class")
        return diff


def banned_constructs(tree: ast.AST) -> list[str]:
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            problems += [
                f"import {a.name}" for a in node.names if a.name.split(".")[0] in BANNED_IMPORTS
            ]
        elif (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.split(".")[0] in BANNED_IMPORTS
        ):
            problems.append(f"from {node.module} import ...")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in BANNED_CALLS
        ):
            problems.append(f"call to {node.func.id}()")
    return problems


def count_defs(tree: ast.AST) -> int:
    return sum(
        isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) for n in ast.walk(tree)
    )
