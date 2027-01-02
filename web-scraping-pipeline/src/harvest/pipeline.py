import logging
from collections.abc import Callable, Collection
from contextlib import AbstractContextManager, nullcontext
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from typing import Protocol

from .archive import Archive, Recorder, Replay, crawl_time, run_name
from .clean import Cleaned, clean
from .config import Config, SourceConfig
from .extract import SOURCES, Pages, Raw, Source
from .http import Fetcher
from .quality import Check, assess

log = logging.getLogger(__name__)


@dataclass
class RunReport:
    source: str
    status: str
    pages: int = 0
    unchanged_pages: int = 0
    failed_pages: int = 0
    retries: int = 0
    loaded: int = 0
    rejected: int = 0
    duplicates: int = 0
    message: str | None = None
    archived_as: str | None = None


class Store(Protocol):
    def start_run(self, source: str, crawled_at: datetime | None, kind: str) -> int: ...
    def finish_run(self, run_id: int, status: str, message: str | None, **counts) -> None: ...
    def quarantine(self, run_id: int, rejected: list) -> None: ...
    def record_checks(self, run_id: int, checks: list[Check]) -> None: ...
    def volumes(self, source: str, crawled_at: datetime) -> list[int]: ...
    def prices(self, before: date) -> dict[str, int]: ...
    def load(self, run_id: int, records: list, today: date) -> None: ...


def extract(source: Source) -> tuple[list[Raw], str | None]:
    """Whatever was read before a failure is kept, along with the problem."""
    raws: list[Raw] = []
    try:
        for raw in source.records():
            raws.append(raw)
    except Exception as exc:
        log.exception("%s: extraction stopped", source.name)
        return raws, f"{type(exc).__name__}: {exc}"
    if source.truncated:
        return raws, "page limit reached"
    if source.failed_pages:
        failed = len(source.failed_pages)
        return raws, f"{failed} page{'' if failed == 1 else 's'} could not be fetched"
    return raws, None


def judge(cleaned: Cleaned, problem: str | None, checks: list[Check]) -> tuple[str, str | None]:
    if not cleaned.records:
        return "failed", problem or "no valid records"
    if blocking := [str(c) for c in checks if c.blocks]:
        return "failed", f"{'; '.join(blocking)}; nothing loaded"
    return ("partial", problem) if problem else ("succeeded", None)


def run_source(
    name: str,
    config: Config,
    fetcher: Fetcher,
    store: Store | None,
    archive: Archive | None = None,
    accept: Collection[str] = (),
    now: datetime | None = None,
) -> RunReport:
    """Crawl one source. `store=None` is a dry run. Never raises for a problem with the source."""
    now = now or datetime.now(UTC)
    run = run_name(now) if archive else None

    def pages():
        return Recorder(fetcher, archive, name, run) if archive else nullcontext(fetcher)

    return _process(name, config, pages, store, accept, now, "crawl", run)


def replay_source(
    name: str,
    config: Config,
    archive: Archive,
    run: str,
    store: Store | None,
    accept: Collection[str] = (),
) -> RunReport:
    """Parse an archived crawl again, and load it under the day it was fetched."""

    def pages():
        return nullcontext(Replay(archive, name, run))

    return _process(name, config, pages, store, accept, crawl_time(run), "replay", run)


def _process(
    name: str,
    config: Config,
    open_pages: Callable[[], AbstractContextManager[Pages]],
    store: Store | None,
    accept: Collection[str],
    crawled_at: datetime,
    kind: str,
    run: str | None,
) -> RunReport:
    settings = config.sources[name]
    today = crawled_at.astimezone(UTC).date()
    run_id = store.start_run(name, crawled_at, kind) if store else 0
    report = RunReport(name, "failed", archived_as=run)
    try:
        with open_pages() as pages:
            raws, problem = _read(name, settings, pages, report)
        cleaned = clean(name, raws)
        checks = assess(
            cleaned,
            config,
            complete=problem is None,
            volumes=store.volumes(name, crawled_at) if store else (),
            prices=store.prices(today) if store and name == "books" else None,
            accept=accept,
        )
        status, message = judge(cleaned, problem, checks)
        report.rejected, report.duplicates = len(cleaned.rejected), cleaned.duplicates
        if store:
            store.quarantine(run_id, cleaned.rejected)
            store.record_checks(run_id, checks)
        if status != "failed":
            if store:
                store.load(run_id, cleaned.records, today)
            report.loaded = len(cleaned.records)
        report.status, report.message = status, message
    except Exception as exc:
        log.exception("%s: run failed", name)
        report.status, report.message = "failed", f"{type(exc).__name__}: {exc}"
    finally:
        if store:
            counts = {k: v for k, v in asdict(report).items() if isinstance(v, int)}
            store.finish_run(run_id, report.status, report.message, **counts)
    return report


def _read(
    name: str, settings: SourceConfig, pages: Pages, report: RunReport
) -> tuple[list[Raw], str | None]:
    retries, unchanged = pages.retries, pages.unchanged  # a fetcher counts across sources
    source = SOURCES[name](pages, str(settings.url), settings.max_pages)
    raws, problem = extract(source)
    report.pages, report.failed_pages = source.pages, len(source.failed_pages)
    report.retries = pages.retries - retries
    report.unchanged_pages = pages.unchanged - unchanged
    return raws, problem
