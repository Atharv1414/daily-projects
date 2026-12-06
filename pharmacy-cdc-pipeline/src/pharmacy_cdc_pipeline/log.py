"""Reading the change log, an unreliable transport, and the consumer-side reorder buffer."""

from __future__ import annotations

import json
import random
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from .model import ChangeEvent, Op, SequenceGapError
from .source import SourceDatabase


class LogReader:
    """Polls the source's change log in LSN order and turns rows into :class:`ChangeEvent`."""

    def __init__(self, source: SourceDatabase, batch_size: int = 2_000) -> None:
        self.source = source
        self.batch_size = batch_size

    def poll(self, after_lsn: int) -> list[ChangeEvent]:
        events: list[ChangeEvent] = []
        prev = after_lsn
        for row in self.source.read_log(after_lsn, self.batch_size):
            events.append(
                ChangeEvent(
                    lsn=row["lsn"],
                    prev_lsn=prev,
                    txid=row["txid"],
                    table=row["tbl"],
                    op=Op(row["op"]),
                    key=tuple(json.loads(row["pk"])) if row["pk"] else (),
                    before=json.loads(row["before"]) if row["before"] else None,
                    after=json.loads(row["after"]) if row["after"] else None,
                    commit_ts=datetime.fromisoformat(row["commit_ts"]),
                )
            )
            prev = row["lsn"]
        return events


@dataclass
class ChaosSettings:
    """How badly the transport behaves (a message queue with at-least-once delivery)."""

    duplicate_rate: float = 0.0
    swap_rate: float = 0.0
    max_batch: int = 500


class ChaoticTransport:
    """Splits events into batches, redelivers some batches and swaps neighbours.

    This is what a consumer behind Kafka or a cloud queue must survive: at-least-once delivery
    with no ordering promise across retries.
    """

    def __init__(self, settings: ChaosSettings, seed: int = 11) -> None:
        self.settings = settings
        self.rng = random.Random(seed)
        self.duplicated = 0
        self.swapped = 0

    def deliver(self, events: list[ChangeEvent]) -> list[list[ChangeEvent]]:
        batches: list[list[ChangeEvent]] = []
        i = 0
        while i < len(events):
            size = self.rng.randint(1, self.settings.max_batch)
            batch = events[i : i + size]
            batches.append(batch)
            if self.rng.random() < self.settings.duplicate_rate:
                batches.append(list(batch))
                self.duplicated += len(batch)
            i += size
        for j in range(len(batches) - 1):
            if self.rng.random() < self.settings.swap_rate:
                batches[j], batches[j + 1] = batches[j + 1], batches[j]
                self.swapped += 1
        return batches


class ReorderBuffer:
    """Turns an at-least-once, out-of-order stream back into an exactly-once ordered one.

    Events are held until the chain ``prev_lsn -> lsn`` continues from the last released event.
    Anything at or below that point is a duplicate and dropped. Releases stop at the last
    COMMIT marker, so the caller only ever sees whole source transactions.
    """

    def __init__(self, released_lsn: int, max_pending: int = 200_000) -> None:
        self.released_lsn = released_lsn
        self.max_pending = max_pending
        self._pending: dict[int, ChangeEvent] = {}  # keyed by prev_lsn
        self._open_tx: list[ChangeEvent] = []
        self.duplicates = 0
        self.out_of_order = 0

    @property
    def pending(self) -> int:
        return len(self._pending) + len(self._open_tx)

    def offer(self, events: Iterable[ChangeEvent]) -> list[ChangeEvent]:
        tail = self._open_tx[-1].lsn if self._open_tx else self.released_lsn
        expected = tail
        for e in events:
            if e.lsn <= tail or (
                e.prev_lsn in self._pending and self._pending[e.prev_lsn].lsn == e.lsn
            ):
                self.duplicates += 1
                continue
            if e.prev_lsn != expected:
                self.out_of_order += 1  # a discontinuity: this run arrived ahead of a gap
            expected = e.lsn
            self._pending[e.prev_lsn] = e
        if len(self._pending) > self.max_pending:
            raise SequenceGapError(
                f"{len(self._pending)} events waiting for LSN after {self.released_lsn}: "
                "the stream has a gap that will not fill"
            )

        ready: list[ChangeEvent] = []
        tail = self._open_tx[-1].lsn if self._open_tx else self.released_lsn
        while tail in self._pending:
            event = self._pending.pop(tail)
            self._open_tx.append(event)
            tail = event.lsn
            if event.op is Op.COMMIT:
                ready.extend(self._open_tx)
                self._open_tx = []
                self.released_lsn = event.lsn
        return ready
