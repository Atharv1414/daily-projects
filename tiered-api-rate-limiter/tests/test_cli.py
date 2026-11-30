import pytest

from api_rate_limiter import __version__
from api_rate_limiter.__main__ import main
from api_rate_limiter.config import hash_key


def test_compare_prints_both_scenarios(capsys):
    assert main(["compare"]) == 0
    out = capsys.readouterr().out
    assert "Boundary burst" in out and "Shared key" in out
    assert out.count("sliding_window_counter") == 2


def test_compare_single_scenario(capsys):
    assert main(["compare", "--scenario", "boundary", "--limit", "10", "--window", "10"]) == 0
    out = capsys.readouterr().out
    assert "limit 10 per 10 s, 20 requests" in out and "Shared key" not in out


def test_contention_reports_ok(capsys):
    assert main(["contention", "--threads", "4", "--requests", "10", "--limit", "20"]) == 0
    assert "admitted 20 -> OK" in capsys.readouterr().out


def test_plans_and_hash_key(capsys):
    assert main(["plans"]) == 0
    assert "sliding_window_counter" in capsys.readouterr().out
    assert main(["hash-key", "demo-free-key"]) == 0
    assert capsys.readouterr().out.strip() == hash_key("demo-free-key")


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert __version__ in capsys.readouterr().out
