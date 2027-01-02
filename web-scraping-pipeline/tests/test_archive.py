import gzip
from datetime import UTC, datetime

import pytest

from harvest.archive import Archive, ArchiveError, Recorder, Replay, crawl_time, run_name
from harvest.http import Fetcher, FetchError
from harvest.pipeline import replay_source, run_source

DAY1 = datetime(2026, 1, 1, 6, tzinfo=UTC)
DAY2 = datetime(2026, 1, 2, 6, tzinfo=UTC)
PAGE = "/catalogue/category/travel/page-2.html"


def crawl(config, archive, now, name="books"):
    return run_source(name, config, Fetcher(config.http), None, archive, now=now)


def blobs(archive):
    return sorted(archive._root.glob("blobs/*/*.gz"))


def test_run_names_sort_by_time_and_round_trip():
    later = DAY1.replace(microsecond=5)
    assert run_name(DAY1) < run_name(later) < run_name(DAY2)
    assert crawl_time(run_name(later)) == later


def test_replay_matches_the_crawl_without_the_site(site, config, archive):
    live = crawl(config, archive, DAY1)
    before = site.hits.total()
    again = replay_source("books", config, archive, live.archived_as, None)
    assert site.hits.total() == before
    assert (again.status, again.loaded, again.pages) == ("succeeded", 4, live.pages)
    assert again.duplicates == live.duplicates


def test_unchanged_pages_are_downloaded_once(site, config, archive):
    first = crawl(config, archive, DAY1)
    stored = blobs(archive)
    second = crawl(config, archive, DAY2)
    # Four pages, of which the home page has no validators.
    assert (first.unchanged_pages, second.unchanged_pages, second.pages) == (0, 3, 4)
    assert second.loaded == first.loaded
    assert blobs(archive) == stored


def test_a_changed_page_is_downloaded_and_both_versions_kept(site, config, archive):
    first = crawl(config, archive, DAY1)
    site.pages[PAGE] = site.pages[PAGE].replace("C Book", "C Book, 2nd edition")
    second = crawl(config, archive, DAY2)
    assert second.unchanged_pages == 2

    def page(run):
        return Replay(archive, "books", run).get(site.url + PAGE).body.decode()

    assert "2nd edition" not in page(first.archived_as)
    assert "2nd edition" in page(second.archived_as)


@pytest.mark.parametrize("damage", ["delete", "truncate", "swap"])
def test_damaged_pages_are_downloaded_again(site, config, archive, damage):
    crawl(config, archive, DAY1)
    for path in blobs(archive):
        if damage == "delete":
            path.unlink()
        elif damage == "truncate":
            path.write_bytes(path.read_bytes()[:20])
        else:
            path.write_bytes(gzip.compress(b"something else"))
    report = crawl(config, archive, DAY2)
    assert (report.status, report.loaded, report.unchanged_pages) == ("succeeded", 4, 0)


def test_damaged_pages_repair_themselves(site, config, archive):
    run = crawl(config, archive, DAY1).archived_as
    for path in blobs(archive):
        path.write_bytes(b"not gzip")
    assert replay_source("books", config, archive, run, None).status == "failed"
    crawl(config, archive, DAY2)
    assert replay_source("books", config, archive, run, None).status == "succeeded"


def test_replay_of_an_incomplete_crawl_is_also_incomplete(site, config, archive):
    site.faults[PAGE] = [(404, {})]
    live = crawl(config, archive, DAY1)
    again = replay_source("books", config, archive, live.archived_as, None)
    assert live.status == again.status == "partial"
    assert live.failed_pages == again.failed_pages == 1


def test_replay_cannot_read_pages_that_were_never_fetched(site, config, archive):
    run = crawl(config, archive, DAY1).archived_as
    with pytest.raises(ArchiveError, match="not part of"):
        Replay(archive, "books", run).get(site.url + "/elsewhere")


def test_an_interrupted_crawl_is_not_offered_for_replay(site, config, archive):
    with (
        pytest.raises(KeyboardInterrupt),
        Recorder(Fetcher(config.http), archive, "books", run_name(DAY1)) as recorder,
    ):
        recorder.get(site.url + "/")
        raise KeyboardInterrupt
    assert archive.runs("books") == []
    assert crawl(config, archive, DAY2).status == "succeeded"


def test_failed_pages_are_archived_as_failures(site, config, archive):
    site.faults[PAGE] = [(404, {})]
    with (
        Recorder(Fetcher(config.http), archive, "books", run_name(DAY1)) as recorder,
        pytest.raises(FetchError),
    ):
        recorder.get(site.url + PAGE)
    entry = archive.entries("books", run_name(DAY1))[site.url + PAGE]
    assert "404" in entry.error and entry.sha256 is None


def test_finding_a_crawl(config, site, archive):
    with pytest.raises(ValueError, match="there are: none"):
        archive.find("books")
    runs = [crawl(config, archive, day).archived_as for day in (DAY1, DAY2)]
    assert archive.find("books") == runs[1]
    assert archive.find("books", "20260101") == runs[0]
    for bad in ("202601", "2027", "../"):
        with pytest.raises(ValueError, match="match"):
            archive.find("books", bad)


def test_sources_do_not_share_crawls(config, site, archive):
    crawl(config, archive, DAY1)
    crawl(config, archive, DAY1, "quotes")
    assert len(archive.runs("books")) == len(archive.runs("quotes")) == 1
    assert Archive(archive._root).runs("other") == []
