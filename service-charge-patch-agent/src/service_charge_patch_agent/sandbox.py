"""A throwaway copy of the target project. Every path is resolved inside it or refused."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from .errors import PolicyViolation, ToolError
from .faults import Fault

FIXTURE = Path(str(resources.files(__package__) / "fixture"))
HOLDOUT = Path(str(resources.files(__package__) / "holdout" / "test_holdout.py"))
MAX_READ_BYTES = 40_000


@dataclass
class TestRun:
    passed: int
    failed: int
    errors: int
    timed_out: bool
    failures: list[str] = field(default_factory=list)
    output: str = ""

    @property
    def ok(self) -> bool:
        return self.failed == 0 and self.errors == 0 and not self.timed_out and self.passed > 0

    def summary(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "errors": self.errors,
            "timed_out": self.timed_out,
            "failing_tests": self.failures[:10],
            "output_tail": self.output[-2500:],
        }


_COUNT = re.compile(r"(\d+) (passed|failed|error|errors)")
_FAIL = re.compile(r"^(?:FAILED|ERROR) (\S+)", re.MULTILINE)


def parse_pytest(output: str, timed_out: bool = False) -> TestRun:
    counts = {"passed": 0, "failed": 0, "error": 0}
    tail = output.strip().splitlines()[-1] if output.strip() else ""
    for n, kind in _COUNT.findall(tail):
        counts["error" if kind.startswith("error") else kind] += int(n)
    return TestRun(
        counts["passed"],
        counts["failed"],
        counts["error"],
        timed_out,
        _FAIL.findall(output),
        output,
    )


class Sandbox:
    """Owns a temp directory holding a copy of the project."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    @classmethod
    def create(cls, fault: Fault | None = None, source: Path = FIXTURE) -> Sandbox:
        root = Path(tempfile.mkdtemp(prefix="patch-sandbox-"))
        shutil.copytree(
            source, root, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__")
        )
        box = cls(root)
        if fault is not None:
            box._edit(fault.path, fault.original, fault.mutated)
            for path, old, new in fault.extra:
                box._edit(path, old, new)
        return box

    def clone(self) -> Sandbox:
        return Sandbox.create(source=self.root)

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def resolve(self, path: str) -> Path:
        """Refuses absolute paths, `..`, and anything resolving (via symlinks) outside the root."""
        if not path or "\x00" in path:
            raise PolicyViolation("path", "empty or invalid path")
        candidate = Path(path)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise PolicyViolation("sandbox", f"{path!r} is outside the project")
        full = (self.root / candidate).resolve()
        if full != self.root and self.root not in full.parents:
            raise PolicyViolation("sandbox", f"{path!r} resolves outside the project")
        return full

    def rel(self, full: Path) -> str:
        return full.relative_to(self.root).as_posix()

    def files(self, pattern: str = "**/*.py") -> list[str]:
        return sorted(
            self.rel(p)
            for p in self.root.glob(pattern)
            if p.is_file() and "__pycache__" not in p.parts
        )

    def read(self, path: str) -> str:
        full = self.resolve(path)
        if not full.is_file():
            raise ToolError(f"no such file: {path}")
        data = full.read_bytes()[:MAX_READ_BYTES]
        return data.decode("utf-8", errors="replace")

    def write(self, path: str, text: str) -> None:
        self.resolve(path).write_text(text, encoding="utf-8")

    def _edit(self, path: str, old: str, new: str) -> None:
        text = self.read(path)
        if text.count(old) != 1:
            raise ValueError(f"fault text must occur once in {path}: {old!r}")
        self.write(path, text.replace(old, new))

    def run_tests(
        self, *, hidden: bool = False, selector: str | None = None, timeout: float = 60
    ) -> TestRun:
        """Runs pytest in a subprocess with a clean environment: no API keys, no proxies."""
        target = self.root
        work: Sandbox | None = None
        if hidden:
            work = self.clone()
            shutil.copy(HOLDOUT, work.root / "tests" / "test_holdout.py")
            target = work.root
        args = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--tb=short",
            "-rfE",
            "--no-header",
        ]
        if selector:
            if not re.fullmatch(r"[\w/.:\[\]-]+", selector) or ".." in selector:
                raise PolicyViolation("selector", f"unsafe test selector {selector!r}")
            args.append(selector)
        env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": "0",
        }
        try:
            proc = subprocess.run(
                args,
                cwd=target,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            return parse_pytest(proc.stdout + proc.stderr)
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout if isinstance(exc.stdout, str) else ""
            return parse_pytest(out, timed_out=True)
        finally:
            if work is not None:
                work.close()
