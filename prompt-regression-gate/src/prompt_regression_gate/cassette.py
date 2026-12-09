"""Record and replay model answers, so a live run can be re-checked later without new API calls.

The key is a hash of everything that decides the answer: model, prompt text, case message and
sample number. Change any of them and the old recording is simply not used.
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any


def cassette_key(model: str, prompt_sha: str, message: str, sample: int) -> str:
    raw = "\x1f".join([model, prompt_sha, message, str(sample)])
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


class Cassette:
    """A JSON-lines file of recorded answers. Thread-safe; bad lines are skipped and counted."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self.entries: dict[str, dict[str, Any]] = {}
        self.skipped_lines = 0
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                    self.entries[entry["key"]] = entry
                except (json.JSONDecodeError, KeyError, TypeError):
                    self.skipped_lines += 1

    def get(self, key: str) -> dict[str, Any] | None:
        return self.entries.get(key)

    def put(self, key: str, entry: dict[str, Any]) -> None:
        with self._lock:
            if key in self.entries:
                return
            record = {"key": key, **entry}
            self.entries[key] = record
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
