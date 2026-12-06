"""The replication pipeline: poll, reorder, snapshot windows, quality, apply, checkpoint.

Incremental snapshots follow Netflix's DBLog algorithm. For each chunk the snapshotter writes a
LOW watermark into the source log, reads the chunk with a plain SELECT, then writes a HIGH
watermark. When the consumer meets the LOW watermark it starts recording which keys the log
touches; at the HIGH watermark it emits the chunk rows except those keys, because the log
already carries a newer value for them. No locks, no pause in streaming, and the snapshot
never overwrites a newer change with an older one.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from . import quality
from .config import Settings
from .log import ChaoticTransport, LogReader, ReorderBuffer
from .model import TABLES, ChangeEvent, IncompatibleSchemaError, Op
from .source import SourceDatabase
from .warehouse import Warehouse

log = logging.getLogger(__name__)


@dataclass
class Chunk:
    chunk_id: str
    table: str
    rows: list[dict[str, Any]]
    last_key: tuple[Any, ...] | None
    done: bool
    touched: set[tuple[Any, ...]] = field(default_factory=set)
    open: bool = False


@dataclass
class RunStats:
    polls: int = 0
    events_read: int = 0
    events_applied: int = 0
    snapshot_rows: int = 0
    snapshot_rows_superseded: int = 0
    batches: int = 0
    quarantined: int = 0
    dq_issues: int = 0
    schema_changes: int = 0
    seconds_applying: float = 0.0
    lag_samples: list[tuple[int, int]] = field(default_factory=list)  # (source lsn, checkpoint)


class ReplicationPipeline:
    def __init__(
        self,
        source: SourceDatabase,
        warehouse: Warehouse,
        settings: Settings | None = None,
        transport: ChaoticTransport | None = None,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.source = source
        self.warehouse = warehouse
        self.settings = settings or Settings()
        self.reader = LogReader(source, self.settings.poll_size)
        self.transport = transport
        self.clock = clock
        self.stats = RunStats()
        start = warehouse.checkpoint()
        self.started_fresh = start is None
        self.read_lsn = start if start is not None else 0
        self.buffer = ReorderBuffer(self.read_lsn)
        self.chunks: dict[str, Chunk] = {}

    # -- bootstrap ---------------------------------------------------------------------------

    def bootstrap(self, between_chunks: Callable[[], None] | None = None) -> None:
        """First run: start streaming from the end of the log, then snapshot every table.

        The log may have been purged, so history before now is taken from the tables, not the
        log. ``between_chunks`` lets tests and the demo keep writing while the snapshot runs.
        """
        self.start_from_log_end()
        for table in TABLES:
            self.snapshot_table(table, between_chunks)

    def start_from_log_end(self) -> None:
        """On a first run, records the current end of the log as the streaming start point."""
        if self.started_fresh:
            self.read_lsn = self.source.max_lsn()
            self.buffer = ReorderBuffer(self.read_lsn)
            self.warehouse.apply([], self.read_lsn)
            self.started_fresh = False

    def snapshot_table(self, table: str, between_chunks: Callable[[], None] | None = None) -> int:
        last_key, done = self.warehouse.snapshot_progress(table)
        # Fix the end of the key range now. Rows inserted later arrive through the log, so a
        # busy table cannot keep the snapshot chasing its own tail.
        bound = self.source.max_key(TABLES[table])
        if bound is None and not done:
            self.warehouse.apply(
                [], self.buffer.released_lsn, snapshot_progress={table: (None, True, 0)}
            )
            return 0
        rows = 0
        while not done:
            chunk = self._next_chunk(table, last_key, bound)
            rows += len(chunk.rows)
            self.sync()
            last_key, done = chunk.last_key, chunk.done
            if between_chunks:
                between_chunks()
        return rows

    def _next_chunk(
        self, table: str, after_key: tuple[Any, ...] | None, bound: tuple[Any, ...] | None
    ) -> Chunk:
        spec = TABLES[table]
        chunk_id = uuid.uuid4().hex[:12]
        chunk = Chunk(chunk_id, table, [], after_key, False)
        self.chunks[chunk_id] = chunk
        self.source.write_watermark("low", chunk_id, self.clock())
        rows = self.source.select_chunk(spec, after_key, self.settings.chunk_size, bound)
        if self.settings.on_chunk_read:
            self.settings.on_chunk_read()
        self.source.write_watermark("high", chunk_id, self.clock())
        chunk.rows = rows
        chunk.last_key = tuple(rows[-1][k] for k in spec.key) if rows else after_key
        chunk.done = len(rows) < self.settings.chunk_size or chunk.last_key == bound
        return chunk

    def resnapshot(self, table: str) -> int:
        """Rebuilds a halted table from the source after an incompatible schema change."""
        self.warehouse.reset_for_resnapshot(table, self.source.columns(table), self.read_lsn)
        return self.snapshot_table(table)

    # -- streaming ---------------------------------------------------------------------------

    def sync(self, max_polls: int | None = None) -> int:
        """Reads the log until caught up (or ``max_polls``) and applies it. Returns events read."""
        total = 0
        polls = 0
        while max_polls is None or polls < max_polls:
            events = self.reader.poll(self.read_lsn)
            polls += 1
            self.stats.polls += 1
            if not events:
                break
            self.read_lsn = events[-1].lsn
            total += len(events)
            self.stats.events_read += len(events)
            batches = self.transport.deliver(events) if self.transport else [events]
            for batch in batches:
                ready = self.buffer.offer(batch)
                if ready:
                    self._process(ready)
            self.stats.lag_samples.append((self.source.max_lsn(), self.buffer.released_lsn))
        return total

    def _process(self, events: list[ChangeEvent]) -> None:
        """Turns ordered, whole transactions into warehouse batches."""
        out: list[ChangeEvent] = []
        quarantined: list[tuple[ChangeEvent, str]] = []
        progress: dict[str, tuple[tuple[Any, ...] | None, bool, int]] = {}
        halted = self.warehouse.halted()

        def flush(upto: int) -> None:
            started = time.perf_counter()
            dq = quality.check(out)
            self.warehouse.apply(
                list(out),
                upto,
                quarantined=list(quarantined),
                dq_issues=dq,
                snapshot_progress=dict(progress),
            )
            self.stats.seconds_applying += time.perf_counter() - started
            self.stats.events_applied += sum(1 for e in out if e.op is not Op.READ)
            self.stats.quarantined += len(quarantined)
            self.stats.dq_issues += len(dq)
            self.stats.batches += 1
            out.clear()
            quarantined.clear()
            progress.clear()

        for e in events:
            if e.op is Op.WATERMARK:
                assert e.after is not None
                chunk = self.chunks.get(e.after["chunk"])
                if chunk is None:
                    out.append(e)  # a watermark from a run that crashed: nothing to do
                    continue
                if e.after["kind"] == "low":
                    chunk.open = True
                else:
                    reads = self._emit_chunk(chunk, e)
                    out.extend(reads)
                    progress[chunk.table] = (chunk.last_key, chunk.done, len(reads))
                    del self.chunks[chunk.chunk_id]
                out.append(e)
            elif e.op is Op.SCHEMA:
                if e.table in halted:
                    quarantined.append((e, f"table halted: {halted[e.table]}"))
                    out.append(e)
                    continue
                # Apply what came before, so the DDL lands between the right rows.
                flush(e.prev_lsn)
                try:
                    self.warehouse.evolve_schema(e)
                    self.stats.schema_changes += 1
                except IncompatibleSchemaError as exc:
                    log.error("halting %s: %s", e.table, exc)
                    self.warehouse.halt(e.table, str(exc), e.lsn)
                    halted[e.table] = str(exc)
                    quarantined.append((e, str(exc)))
                out.append(e)
            elif e.op.is_row_change:
                for chunk in self.chunks.values():
                    if chunk.open and chunk.table == e.table:
                        chunk.touched.add(e.key)
                image = e.after or e.before or {}
                if e.table in halted:
                    quarantined.append((e, f"table halted: {halted[e.table]}"))
                elif unknown := self.warehouse.unknown_columns(e.table, image):
                    reason = f"columns {unknown} not in the registered schema"
                    self.warehouse.halt(e.table, reason, e.lsn)
                    halted[e.table] = reason
                    quarantined.append((e, reason))
                else:
                    out.append(e)
            else:
                out.append(e)  # COMMIT markers go to bronze for lineage
            if len(out) >= self.settings.apply_batch and e.op is Op.COMMIT:
                flush(e.lsn)
        if out or quarantined or progress:
            flush(events[-1].lsn)

    def _emit_chunk(self, chunk: Chunk, high: ChangeEvent) -> list[ChangeEvent]:
        spec = TABLES[chunk.table]
        reads: list[ChangeEvent] = []
        for row in chunk.rows:
            key = tuple(row[k] for k in spec.key)
            if key in chunk.touched:
                self.stats.snapshot_rows_superseded += 1
                continue
            reads.append(
                ChangeEvent(
                    high.lsn,
                    high.lsn,
                    high.txid,
                    chunk.table,
                    Op.READ,
                    key,
                    None,
                    row,
                    high.commit_ts,
                )
            )
        self.stats.snapshot_rows += len(reads)
        return reads

    @property
    def lag(self) -> int:
        """Events in the source log that are not yet applied."""
        return self.source.max_lsn() - (self.warehouse.checkpoint() or 0)
