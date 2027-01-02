"""Text that a program may use but not show.

Names, dates of birth and National Insurance numbers come back from tools as `Private`. The sandbox
keeps the mark on anything made from them, and removes them from everything that leaves.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

WITHHELD = "[withheld]"


class Private(str):
    """A string that came from a personal record, or was made from one."""

    __slots__ = ()

    def __iter__(self) -> Iterator[Private]:
        """Letters taken out one at a time keep the mark, in built-in functions as well."""
        return (Private(letter) for letter in str.__iter__(self))


def holds_private(value: Any) -> bool:
    if isinstance(value, Private):
        return True
    if isinstance(value, dict):
        return any(holds_private(k) or holds_private(v) for k, v in value.items())
    if isinstance(value, list | tuple | set | frozenset):
        return any(holds_private(v) for v in value)
    return False


def withhold(value: Any) -> tuple[Any, int]:
    """A copy that is safe to show, and how many private values were taken out."""
    if isinstance(value, Private):
        return WITHHELD, 1
    if isinstance(value, dict):
        out, count = {}, 0
        for key, item in value.items():
            safe_key, a = withhold(key)
            safe_item, b = withhold(item)
            if safe_key in out:  # two people must not become one
                safe_key = f"{safe_key} {len(out) + 1}"
            out[safe_key] = safe_item
            count += a + b
        return out, count
    if isinstance(value, list | tuple | set | frozenset):
        pairs = [withhold(v) for v in value]
        safe = [v for v, _ in pairs]
        return tuple(safe) if isinstance(value, tuple) else safe, sum(n for _, n in pairs)
    return value, 0
