"""The metadata catalog: runs, materialisations, current versions and check results (SQLite).

The catalog is separate from the warehouse on purpose: it is small, transactional and written by
every step, while the warehouse holds the data. One connection guarded by a lock is enough for an
in-process orchestrator; WAL mode keeps readers (``status``) from blocking the writer.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
create table if not exists runs (
    run_id      text primary key,
    started_at  text not null,
    finished_at text,
    selection   text not null,
    status      text not null default 'running'
        check (status in ('running', 'success', 'failed', 'partial'))
);
create table if not exists materialisations (
    id             integer primary key autoincrement,
    run_id         text not null references runs (run_id),
    asset          text not null,
    partition      text not null,
    status         text not null
        check (status in ('success', 'failed', 'check_failed', 'skipped', 'cutoff')),
    attempt        integer not null default 1,
    data_version   text,
    code_version   text,
    input_versions text,
    rows           integer,
    error          text,
    started_at     text not null,
    finished_at    text not null
);
create index if not exists ix_mat_asset on materialisations (asset, partition);
create table if not exists current_versions (
    asset           text not null,
    partition       text not null,
    data_version    text not null,
    code_version    text not null,
    input_versions  text not null,
    materialisation integer not null references materialisations (id),
    updated_at      text not null,
    primary key (asset, partition)
);
create table if not exists check_results (
    materialisation integer not null references materialisations (id),
    name            text not null,
    passed          integer not null,
    blocking        integer not null,
    detail          text not null
);
"""


@dataclass(frozen=True)
class CurrentVersion:
    data_version: str
    code_version: str
    input_versions: dict[str, str]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class Catalog:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._lock = threading.Lock()
        self._con = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._con.execute("pragma journal_mode = wal")
        self._con.execute("pragma foreign_keys = on")
        self._con.executescript(SCHEMA)

    def close(self) -> None:
        self._con.close()

    def start_run(self, run_id: str, selection: str) -> None:
        with self._lock:
            self._con.execute(
                "insert into runs (run_id, started_at, selection) values (?, ?, ?)",
                (run_id, _now(), selection),
            )

    def finish_run(self, run_id: str, status: str) -> None:
        with self._lock:
            self._con.execute(
                "update runs set finished_at = ?, status = ? where run_id = ?",
                (_now(), status, run_id),
            )

    def record(
        self,
        run_id: str,
        asset: str,
        partition: str,
        status: str,
        *,
        attempt: int = 1,
        data_version: str | None = None,
        code_version: str | None = None,
        input_versions: dict[str, str] | None = None,
        rows: int | None = None,
        error: str | None = None,
        started_at: str | None = None,
        checks: list[tuple[str, bool, bool, str]] | None = None,
    ) -> int:
        """Writes one step outcome; a success also becomes the partition's current version.

        Both writes happen in one transaction, so a crash never leaves a success without its
        version or a version pointing at a missing materialisation.
        """
        inputs = json.dumps(input_versions or {}, sort_keys=True)
        with self._lock:
            cur = self._con.cursor()
            cur.execute("begin immediate")
            try:
                cur.execute(
                    """insert into materialisations (run_id, asset, partition, status, attempt,
                        data_version, code_version, input_versions, rows, error, started_at,
                        finished_at)
                       values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        run_id,
                        asset,
                        partition,
                        status,
                        attempt,
                        data_version,
                        code_version,
                        inputs,
                        rows,
                        error,
                        started_at or _now(),
                        _now(),
                    ),
                )
                mid = int(cur.lastrowid or 0)
                for name, passed, blocking, detail in checks or []:
                    cur.execute(
                        "insert into check_results values (?, ?, ?, ?, ?)",
                        (mid, name, int(passed), int(blocking), detail),
                    )
                if status == "success":
                    cur.execute(
                        """insert into current_versions values (?, ?, ?, ?, ?, ?, ?)
                           on conflict (asset, partition) do update set
                             data_version = excluded.data_version,
                             code_version = excluded.code_version,
                             input_versions = excluded.input_versions,
                             materialisation = excluded.materialisation,
                             updated_at = excluded.updated_at""",
                        (asset, partition, data_version, code_version, inputs, mid, _now()),
                    )
                cur.execute("commit")
            except BaseException:
                cur.execute("rollback")
                raise
            return mid

    def current(self, asset: str, partition: str) -> CurrentVersion | None:
        with self._lock:
            row = self._con.execute(
                """select data_version, code_version, input_versions from current_versions
                   where asset = ? and partition = ?""",
                (asset, partition),
            ).fetchone()
        if row is None:
            return None
        return CurrentVersion(row[0], row[1], json.loads(row[2]))

    def all_current(self) -> dict[tuple[str, str], CurrentVersion]:
        with self._lock:
            rows = self._con.execute(
                "select asset, partition, data_version, code_version, input_versions "
                "from current_versions"
            ).fetchall()
        return {(r[0], r[1]): CurrentVersion(r[2], r[3], json.loads(r[4])) for r in rows}

    def run_summary(self, run_id: str) -> dict[str, int]:
        with self._lock:
            rows = self._con.execute(
                "select status, count(*) from materialisations where run_id = ? group by status",
                (run_id,),
            ).fetchall()
        return {status: n for status, n in rows}

    def failed_checks(self, run_id: str) -> list[tuple[str, str, str, str]]:
        with self._lock:
            return self._con.execute(
                """select m.asset, m.partition, c.name, c.detail
                   from check_results c join materialisations m on m.id = c.materialisation
                   where m.run_id = ? and c.passed = 0 order by m.asset, m.partition""",
                (run_id,),
            ).fetchall()

    def history(self, asset: str, partition: str) -> list[tuple[str, str, str | None]]:
        with self._lock:
            return self._con.execute(
                """select run_id, status, data_version from materialisations
                   where asset = ? and partition = ? order by id""",
                (asset, partition),
            ).fetchall()
