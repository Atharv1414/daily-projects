"""A small, file-based, immutable model registry.

* Every registered model gets a new directory `vNNNN-<hash>` that is written once and made
  read-only. Registering into an existing directory is refused.
* `metadata.json` records the training-data fingerprint, parameters, metrics and the SHA-256 of
  the model file; `load()` re-checks that checksum so a tampered file is never served.
* Aliases (`champion`) live in `aliases.json`, replaced atomically, and every change is appended
  to `audit.jsonl` with a reason. Rollback replays that log to find the previous champion.
"""

from __future__ import annotations

import hashlib
import json
import os
import pickle
import stat
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .exceptions import IntegrityError, RegistryError

MODEL_FILE = "model.pkl"
METADATA_FILE = "metadata.json"


@dataclass(frozen=True)
class ModelVersion:
    version: str
    path: Path
    metadata: dict[str, Any]


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ModelRegistry:
    def __init__(self, root: Path, clock: Any = None) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._clock = clock or (lambda: datetime.now(UTC).isoformat(timespec="seconds"))

    # ------------------------------------------------------------------ versions
    def _next_number(self) -> int:
        numbers = [int(p.name[1:5]) for p in self.root.glob("v[0-9][0-9][0-9][0-9]-*")]
        return max(numbers, default=0) + 1

    def register(
        self,
        model: Any,
        metadata: dict[str, Any],
        extra_files: dict[str, bytes] | None = None,
    ) -> ModelVersion:
        payload = pickle.dumps(model, protocol=pickle.HIGHEST_PROTOCOL)
        digest = hashlib.sha256(payload).hexdigest()
        version = f"v{self._next_number():04d}-{digest[:8]}"
        directory = self.root / version
        try:
            directory.mkdir(parents=False, exist_ok=False)
        except FileExistsError as error:
            message = f"version {version} already exists; versions are immutable"
            raise RegistryError(message) from error
        model_path = directory / MODEL_FILE
        model_path.write_bytes(payload)
        record = {
            **metadata,
            "version": version,
            "model_sha256": digest,
            "registered_at": self._clock(),
        }
        (directory / METADATA_FILE).write_text(json.dumps(record, indent=2, sort_keys=True))
        written = [model_path, directory / METADATA_FILE]
        for name, content in (extra_files or {}).items():
            (directory / name).write_bytes(content)
            written.append(directory / name)
        for path in written:
            path.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        self._audit({"event": "registered", "version": version})
        return ModelVersion(version, directory, record)

    def get(self, version: str) -> ModelVersion:
        directory = self.root / version
        meta_path = directory / METADATA_FILE
        if not meta_path.exists():
            raise RegistryError(f"unknown model version {version!r}")
        return ModelVersion(version, directory, json.loads(meta_path.read_text()))

    def load(self, version: str) -> Any:
        entry = self.get(version)
        model_path = entry.path / MODEL_FILE
        if _sha256(model_path) != entry.metadata["model_sha256"]:
            raise IntegrityError(f"checksum mismatch for {version}: refusing to load")
        # Only files written by register() are loaded, and their checksum was just verified.
        return pickle.loads(model_path.read_bytes())  # noqa: S301

    def read_file(self, version: str, name: str) -> bytes:
        path = self.get(version).path / name
        if not path.exists():
            raise RegistryError(f"{version} has no file {name!r}")
        return path.read_bytes()

    def versions(self) -> list[ModelVersion]:
        return [self.get(p.name) for p in sorted(self.root.glob("v[0-9][0-9][0-9][0-9]-*"))]

    # ------------------------------------------------------------------ aliases
    @property
    def _aliases_path(self) -> Path:
        return self.root / "aliases.json"

    @property
    def _audit_path(self) -> Path:
        return self.root / "audit.jsonl"

    def _audit(self, entry: dict[str, Any]) -> None:
        with self._audit_path.open("a") as handle:
            handle.write(json.dumps({"at": self._clock(), **entry}) + "\n")

    def aliases(self) -> dict[str, str]:
        if not self._aliases_path.exists():
            return {}
        return json.loads(self._aliases_path.read_text())

    def alias(self, name: str) -> str | None:
        return self.aliases().get(name)

    def set_alias(self, name: str, version: str, reason: str) -> None:
        self.get(version)  # must exist
        aliases = self.aliases()
        previous = aliases.get(name)
        aliases[name] = version
        _atomic_write(self._aliases_path, json.dumps(aliases, indent=2, sort_keys=True))
        self._audit(
            {
                "event": "alias",
                "alias": name,
                "version": version,
                "previous": previous,
                "reason": reason,
            }
        )

    def audit_log(self) -> list[dict[str, Any]]:
        if not self._audit_path.exists():
            return []
        return [json.loads(line) for line in self._audit_path.read_text().splitlines() if line]

    def alias_history(self, name: str) -> list[str]:
        return [e["version"] for e in self.audit_log() if e.get("alias") == name]

    def alias_stack(self, name: str) -> list[str]:
        """Versions the alias can fall back through, oldest first.

        A normal promotion pushes; a rollback pops the version it rolled back from, so rolling
        back twice walks further into the past instead of bouncing between two versions.
        """
        stack: list[str] = []
        for entry in self.audit_log():
            if entry.get("alias") != name:
                continue
            if str(entry.get("reason", "")).startswith("rollback:") and stack:
                stack.pop()
            else:
                stack.append(entry["version"])
        return stack

    def rollback(self, name: str, reason: str) -> str:
        """Point the alias back at the version it held before the current one."""
        if self.alias(name) is None:
            raise RegistryError(f"alias {name!r} is not set")
        stack = self.alias_stack(name)
        if len(stack) < 2:
            raise RegistryError(f"no earlier version of {name!r} to roll back to")
        target = stack[-2]
        self.set_alias(name, target, reason=f"rollback: {reason}")
        return target
