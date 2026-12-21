"""Where a value came from and who may see it.

Every value in a running plan carries a label. Labels only ever grow stricter: combining two values
unites their sources and keeps only the readers they share. Nothing in the plan language can remove
a source. The one way back is `confirm`, which swaps an outside value for the firm's own equal one.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Source(StrEnum):
    PLAN = "plan"  # written by the planner, which has only ever seen the user's request
    FIRM = "firm"  # the case management system
    VERIFIED = "verified"  # bank details checked by phoning a number already on file
    OUTSIDE = "outside"  # anything somebody else wrote: emails, invoices, letters


@dataclass(frozen=True)
class Label:
    sources: frozenset[Source] = frozenset({Source.PLAN})
    readers: frozenset[str] | None = None  # None means anybody
    origins: frozenset[str] = frozenset()  # for people: "email E-0007 from ..."

    def join(self, *others: Label) -> Label:
        sources, readers, origins = self.sources, self.readers, self.origins
        for other in others:
            sources |= other.sources
            origins |= other.origins
            if other.readers is not None:
                readers = other.readers if readers is None else readers & other.readers
        return Label(sources, readers, origins)

    @property
    def outside(self) -> bool:
        return Source.OUTSIDE in self.sources

    def allows(self, reader: str) -> bool:
        return self.readers is None or reader in self.readers


PLAN = Label()


def firm(*readers: str, origin: str = "") -> Label:
    allowed = frozenset(readers) if readers else None
    return Label(frozenset({Source.FIRM}), allowed, frozenset({origin} if origin else ()))


@dataclass(frozen=True)
class Labelled:
    value: Any
    label: Label = PLAN

    def under(self, label: Label) -> Labelled:
        return Labelled(self.value, self.label.join(label))


@dataclass(frozen=True)
class Record(Mapping[str, Labelled]):
    """A row from a tool. Each field has its own label."""

    kind: str
    fields: dict[str, Labelled] = field(default_factory=dict)

    def __getitem__(self, name: str) -> Labelled:
        return self.fields[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self.fields)

    def __len__(self) -> int:
        return len(self.fields)


def full_label(item: Labelled) -> Label:
    """The label of a value together with everything inside it."""
    label = item.label
    if isinstance(item.value, Record):
        label = label.join(*(full_label(v) for v in item.value.values()))
    elif isinstance(item.value, list):
        label = label.join(*(full_label(v) for v in item.value))
    return label


def plain(item: Labelled) -> Any:
    """The bare value, for a tool's input check."""
    if isinstance(item.value, Record):
        return {k: plain(v) for k, v in item.value.items()}
    if isinstance(item.value, list):
        return [plain(v) for v in item.value]
    return item.value
