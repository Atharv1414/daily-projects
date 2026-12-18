"""The knowledge graph built from extracted facts, and the alias table for staff mentions."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .corpus import Passage
from .extraction import Fact
from .text import staff_mentions


@dataclass
class FactTable:
    """Facts indexed by (subject, relation), plus how to resolve staff mentions to people.

    The same class serves the whole-handbook graph and the reader's view of a handful of retrieved
    passages: a reader only knows what its passages say.
    """

    facts: list[Fact]
    by_key: dict[tuple[str, str], list[Fact]] = field(default_factory=lambda: defaultdict(list))
    people: dict[str, str] = field(default_factory=dict)  # mention -> full name
    homes: dict[str, str] = field(default_factory=dict)  # entity -> its own passage

    @classmethod
    def build(cls, facts: list[Fact], passages: list[Passage]) -> FactTable:
        table = cls(facts)
        for f in facts:
            table.by_key[(f.subject, f.relation)].append(f)
        for p in passages:
            if p.kind == "person":
                title, first_or_last, last = staff_mentions(p.heading)[0]
                surname = last or first_or_last
                table.people[p.heading] = p.heading
                table.people[f"{title} {surname}"] = p.heading
                table.homes[p.heading] = p.pid
            elif p.kind == "module":
                table.homes[p.entity] = p.pid
            elif p.kind == "department":
                table.homes[p.heading.removeprefix("Department of ")] = p.pid
            elif p.kind == "programme":
                table.homes[p.heading] = p.pid
            elif p.kind == "regulation":
                table.homes[p.entity] = p.pid
        return table

    def get(self, subject: str, relation: str) -> list[Fact]:
        return self.by_key.get((subject, relation), [])

    def resolve_person(self, mention: str) -> str | None:
        return self.people.get(mention)

    def entities(self) -> set[str]:
        return {f.subject for f in self.facts}

    def neighbours(self, entity: str) -> list[tuple[str, str]]:
        """(relation, object) edges out of an entity, for inspection and the CLI."""
        return [(f.relation, f.obj) for f in self.facts if f.subject == entity]

    def stats(self) -> dict[str, int]:
        nodes = self.entities() | {f.obj for f in self.facts}
        return {
            "facts": len(self.facts),
            "nodes": len(nodes),
            "relations": len({f.relation for f in self.facts}),
        }
