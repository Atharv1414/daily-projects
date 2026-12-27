"""Moves the views along the event log, so that a crash at any moment loses and repeats nothing."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from live_marketplace_views.circuit import Circuit
from live_marketplace_views.errors import InvalidEventError, StateError
from live_marketplace_views.plan import Plan
from live_marketplace_views.store import Progress, Store, StoredEvent
from live_marketplace_views.tables import KeyedTable, TableSchema, parse_event
from live_marketplace_views.zset import ZSet


@dataclass(frozen=True)
class BatchReport:
    batch: int
    events: int
    out_of_date: int
    rejected: int
    view_changes: int
    seconds: float


@dataclass
class _Digest:
    """What a run of events comes to."""

    deltas: dict[str, ZSet] = field(default_factory=dict)
    out_of_date: int = 0
    rejected: list[tuple[int, str]] = field(default_factory=list)


class Engine:
    """Views, their position in the log and the log itself share one database.

    A batch is worked out in memory and then written in a single transaction: view changes, refused
    events and the new position, all or nothing. The operators' own state is stored only now and
    then. After a crash it is brought up to date by replaying the log up to the position the views
    are at, without writing anything.
    """

    def __init__(
        self,
        store: Store,
        schemas: Mapping[str, TableSchema],
        views: Mapping[str, Plan],
        *,
        batch_size: int = 1000,
        snapshot_every: int = 50,
        keep_change_batches: int = 1000,
        before_commit: Callable[[int], None] | None = None,
    ) -> None:
        self._store = store
        self._schemas = schemas
        self._batch_size = batch_size
        self._snapshot_every = snapshot_every
        self._keep_change_batches = keep_change_batches
        self._before_commit = before_commit  # lets tests pull the plug
        self.circuit = Circuit(views)
        self.tables = {name: KeyedTable() for name in schemas}
        self.replayed = 0
        self._usable = True
        self._progress = self._recover()

    @property
    def position(self) -> int:
        return self._progress.position

    def _recover(self) -> Progress:
        fingerprint = self.circuit.fingerprint
        progress = self._store.progress()
        if progress is None:
            progress = Progress(0, 0, fingerprint)
            with self._store.transaction():
                self._store.create_views(self.circuit.views)
                self._store.set_progress(progress)
            return progress

        start = 0
        if snapshot := self._store.snapshot(fingerprint):
            start, state = snapshot
            for name, saved in state["tables"].items():
                self.tables[name].load(saved)
            self.circuit.load(state["circuit"])
        if start > progress.position:
            raise StateError("the stored state is ahead of the views")

        missed = self._store.events(start, until=progress.position)
        self.replayed = len(missed)
        # However many events there are, only what they come to in the end goes through the views.
        changes = self.circuit.step(self._digest(missed).deltas)
        if progress.fingerprint != fingerprint:
            # Different definitions: there was no usable snapshot, so ``changes`` is everything.
            progress = Progress(progress.position, progress.batch + 1, fingerprint)
            with self._store.transaction():
                self._store.create_views(self.circuit.views)
                self._write(changes, progress)
        return progress

    def run(self) -> list[BatchReport]:
        """Works through everything in the log."""
        reports = []
        while report := self.process_batch():
            reports.append(report)
        return reports

    def process_batch(self) -> BatchReport | None:
        if not self._usable:
            raise StateError("an earlier batch failed half-way. Start a new engine to recover.")
        events = self._store.events(self._progress.position, self._batch_size)
        if not events:
            return None
        started = time.perf_counter()
        # From here until the commit, memory is ahead of the database.
        self._usable = False
        digest = self._digest(events)
        changes = self.circuit.step(digest.deltas)
        progress = Progress(events[-1].position, self._progress.batch + 1, self.circuit.fingerprint)
        with self._store.transaction():
            for position, reason in digest.rejected:
                self._store.reject(position, reason)
            self._write(changes, progress)
            if progress.batch % self._snapshot_every == 0:
                self._save(progress)
            if self._before_commit:
                self._before_commit(progress.batch)
        self._progress = progress
        self._usable = True
        return BatchReport(
            progress.batch,
            len(events),
            digest.out_of_date,
            len(digest.rejected),
            sum(len(delta) for delta in changes.values()),
            time.perf_counter() - started,
        )

    def save_snapshot(self) -> None:
        """Stores the state now, for a quick start after a planned stop."""
        with self._store.transaction():
            self._save(self._progress)

    def _digest(self, events: Sequence[StoredEvent]) -> _Digest:
        digest = _Digest({name: ZSet() for name in self._schemas})
        for stored in events:
            try:
                event = parse_event(stored.body, self._schemas)
            except InvalidEventError as error:
                digest.rejected.append((stored.position, str(error)))
                continue
            if not self.tables[event.table].apply(event, digest.deltas[event.table]):
                digest.out_of_date += 1
        return digest

    def _write(self, changes: Mapping[str, ZSet], progress: Progress) -> None:
        for name, delta in changes.items():
            self._store.change_view(name, delta, progress.batch, self._keep_change_batches)
        self._store.set_progress(progress)

    def _save(self, progress: Progress) -> None:
        state = {
            "tables": {name: table.save() for name, table in self.tables.items()},
            "circuit": self.circuit.save(),
        }
        self._store.save_snapshot(progress.position, self.circuit.fingerprint, state)
