"""The raw layer: every page as it was fetched, so a crawl can be parsed again without the site.

blobs/ab/abcd….gz              one per distinct page body, named by its SHA-256
runs/books/<crawl time>.jsonl  one line per page asked for, including the ones that failed
"""

import gzip
import hashlib
import json
import os
import zlib
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from .http import Fetcher, FetchError, Page

RUN_FORMAT = "%Y%m%dT%H%M%S.%fZ"


class ArchiveError(FetchError):
    """An archived page is missing or damaged. Treated like any page that cannot be fetched."""


@dataclass(frozen=True)
class Entry:
    url: str
    final_url: str | None = None
    sha256: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    error: str | None = None


def run_name(crawled_at: datetime) -> str:
    return crawled_at.astimezone(UTC).strftime(RUN_FORMAT)


def crawl_time(run: str) -> datetime:
    return datetime.strptime(run, RUN_FORMAT).replace(tzinfo=UTC)


class Archive:
    def __init__(self, root: Path) -> None:
        self._root = root

    def runs(self, source: str) -> list[str]:
        """Finished crawls, oldest first. One that was killed is left as .partial and ignored."""
        return sorted(p.stem for p in (self._root / "runs" / source).glob("*.jsonl"))

    def find(self, source: str, prefix: str = "") -> str:
        """The latest crawl, or the only one whose name starts with the prefix."""
        runs = self.runs(source)
        matches = [r for r in runs if r.startswith(prefix)]
        if not matches or (prefix and len(matches) > 1):
            problem = f"{len(matches)} archived crawls of {source} match '{prefix}'"
            raise ValueError(f"{problem}; there are: {', '.join(runs) or 'none'}")
        return matches[-1]

    def entries(self, source: str, run: str) -> dict[str, Entry]:
        text = self.manifest(source, run).read_text(encoding="utf-8")
        entries = [Entry(**json.loads(line)) for line in text.splitlines()]
        return {e.url: e for e in entries}

    def manifest(self, source: str, run: str) -> Path:
        return self._root / "runs" / source / f"{run}.jsonl"

    def _blob(self, digest: str) -> Path:
        return self._root / "blobs" / digest[:2] / f"{digest}.gz"

    def put(self, body: bytes) -> str:
        """Store a body once, however many crawls see it. A damaged copy is replaced."""
        digest = hashlib.sha256(body).hexdigest()
        path = self._blob(digest)
        try:
            self.body(digest)
        except ArchiveError:
            path.parent.mkdir(parents=True, exist_ok=True)
            unfinished = path.with_suffix(f".{os.getpid()}.tmp")
            unfinished.write_bytes(gzip.compress(body, mtime=0))
            unfinished.replace(path)  # atomic, so a crash never leaves half a page
        return digest

    def body(self, digest: str) -> bytes:
        try:
            body = gzip.decompress(self._blob(digest).read_bytes())
        except (OSError, EOFError, zlib.error) as exc:
            raise ArchiveError(f"archived page {digest[:12]} cannot be read: {exc}") from exc
        if hashlib.sha256(body).hexdigest() != digest:
            raise ArchiveError(f"archived page {digest[:12]} is damaged")
        return body


class Recorder:
    """Fetches live, archives every page, and downloads only pages that changed since last time."""

    def __init__(self, fetcher: Fetcher, archive: Archive, source: str, run: str) -> None:
        self._fetcher, self._archive = fetcher, archive
        previous = archive.runs(source)
        self._known = archive.entries(source, previous[-1]) if previous else {}
        self._path = archive.manifest(source, run)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._unfinished = self._path.with_suffix(".partial")
        self._file = self._unfinished.open("x", encoding="utf-8")

    @property
    def retries(self) -> int:
        return self._fetcher.retries

    @property
    def unchanged(self) -> int:
        return self._fetcher.unchanged

    def __enter__(self) -> "Recorder":
        return self

    def __exit__(self, interrupted, *_exc) -> None:
        self._file.close()
        if interrupted is None:
            self._unfinished.replace(self._path)

    def get(self, url: str) -> Page:
        try:
            page = self._get(url)
        except FetchError as exc:
            # Kept, so that a replay is as incomplete as the crawl was.
            self._write(Entry(url, error=str(exc)))
            raise
        digest = self._archive.put(page.body)
        self._write(Entry(url, page.url, digest, page.etag, page.last_modified))
        return page

    def _get(self, url: str) -> Page:
        known = self._known.get(url)
        if known is None or not known.sha256 or not (known.etag or known.last_modified):
            return self._fetcher.get(url)
        if known.final_url != url:
            return self._fetcher.get(url)  # the validators belong to a different address
        try:
            body = self._archive.body(known.sha256)
        except ArchiveError:
            return self._fetcher.get(url)  # nothing to fall back on, so download it again
        page = self._fetcher.get(url, known.etag, known.last_modified)
        if not page.unchanged:
            return page
        return Page(page.url, body, page.etag, page.last_modified, unchanged=True)

    def _write(self, entry: Entry) -> None:
        self._file.write(json.dumps(asdict(entry)) + "\n")
        self._file.flush()


class Replay:
    """Serves an archived crawl. It never touches the network."""

    retries = unchanged = 0

    def __init__(self, archive: Archive, source: str, run: str) -> None:
        self._archive, self._entries = archive, archive.entries(source, run)

    def get(self, url: str) -> Page:
        entry = self._entries.get(url)
        if entry is None:
            raise ArchiveError(f"{url} was not part of the archived crawl")
        if entry.error or not entry.sha256:
            raise ArchiveError(entry.error or f"{url} has no archived body")
        return Page(entry.final_url or url, self._archive.body(entry.sha256))
