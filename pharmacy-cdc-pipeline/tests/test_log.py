from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pharmacy_cdc_pipeline.log import ChaosSettings, ChaoticTransport, LogReader, ReorderBuffer
from pharmacy_cdc_pipeline.model import ChangeEvent, Op, SequenceGapError
from pharmacy_cdc_pipeline.source import SourceDatabase

from .conftest import T0


def make_events(txn_sizes: list[int], start: int = 0) -> list[ChangeEvent]:
    """Transactions of row changes, each ending with a COMMIT marker; LSNs are contiguous."""
    events: list[ChangeEvent] = []
    lsn = start
    for txid, size in enumerate(txn_sizes, start=1):
        for i in range(size):
            events.append(
                ChangeEvent(
                    lsn + 1,
                    lsn,
                    txid,
                    "stock",
                    Op.UPDATE,
                    (1, f"d{i}"),
                    {"on_hand": 1},
                    {"on_hand": 2},
                    T0,
                )
            )
            lsn += 1
        events.append(ChangeEvent(lsn + 1, lsn, txid, "", Op.COMMIT, (), None, None, T0))
        lsn += 1
    return events


def test_reader_links_each_event_to_the_previous_one(source: SourceDatabase) -> None:
    for i in range(3):
        with source.transaction(T0) as conn:
            conn.execute("INSERT INTO pharmacy VALUES (?, 'F', 'P', 'R')", (i,))
    events = LogReader(source, batch_size=4).poll(0)
    assert [e.prev_lsn for e in events] == [0] + [e.lsn for e in events[:-1]]
    assert len(events) == 4


def test_in_order_stream_passes_straight_through() -> None:
    events = make_events([2, 1, 3])
    buffer = ReorderBuffer(0)
    assert buffer.offer(events) == events
    assert buffer.released_lsn == events[-1].lsn


def test_incomplete_transaction_is_held_back() -> None:
    events = make_events([2, 2])
    buffer = ReorderBuffer(0)
    assert buffer.offer(events[:4]) == events[:3]  # first txn only
    assert buffer.pending == 1
    assert buffer.offer(events[4:]) == events[3:]


def test_duplicates_are_dropped_even_after_release() -> None:
    events = make_events([3])
    buffer = ReorderBuffer(0)
    buffer.offer(events)
    assert buffer.offer(events) == []
    assert buffer.duplicates == len(events)


def test_out_of_order_batches_are_resequenced() -> None:
    events = make_events([2, 2, 2])
    buffer = ReorderBuffer(0)
    assert buffer.offer(events[6:]) == []
    assert buffer.offer(events[3:6]) == []
    assert buffer.offer(events[:3]) == events
    assert buffer.out_of_order >= 1


def test_a_gap_that_never_fills_is_reported() -> None:
    events = make_events([50])
    buffer = ReorderBuffer(0, max_pending=10)
    with pytest.raises(SequenceGapError):
        buffer.offer(events[1:])  # the first event is lost for good


@settings(max_examples=60, deadline=None)
@given(
    sizes=st.lists(st.integers(min_value=0, max_value=6), min_size=1, max_size=40),
    dup=st.floats(min_value=0, max_value=0.5),
    swap=st.floats(min_value=0, max_value=0.9),
    seed=st.integers(min_value=0, max_value=10_000),
)
def test_any_chaos_yields_the_original_sequence_exactly_once(
    sizes: list[int], dup: float, swap: float, seed: int
) -> None:
    events = make_events(sizes)
    transport = ChaoticTransport(ChaosSettings(dup, swap, max_batch=5), seed=seed)
    buffer = ReorderBuffer(0)
    released: list[ChangeEvent] = []
    for batch in transport.deliver(events):
        released.extend(buffer.offer(batch))
    assert released == events
