from dataclasses import asdict

from leave_booking.__main__ import main, seed
from leave_booking.database import make_engine, make_session_factory
from leave_booking.simulation import format_report, simulate_year


def _run(seed_value: int = 42):
    engine = make_engine("sqlite://")
    with make_session_factory(engine).begin() as session:
        report = simulate_year(session, 2027, seed_value)
    engine.dispose()
    return report


def test_simulation_is_reproducible_and_consistent():
    first, second = _run(), _run()
    assert asdict(first) == asdict(second)
    assert first.submitted == sum(first.refused.values()) + first.approved + first.rejected_cover
    assert first.rejected_cover > 0 and first.cancelled > 0
    assert abs(first.carried_total + first.forfeited_total - first.unused_total) < 1e-9
    assert sum(first.days_by_month.values()) == first.days_approved
    assert first.leaver["leaving_date"] == "2027-06-30"
    assert asdict(_run(7)) != asdict(first)


def test_report_works_when_nobody_works_three_days():
    assert _run(5).sample_balance["pattern"] == "MON,TUE,WED,THU"  # the shortest week in this company


def test_report_text_and_cli(capsys, tmp_path):
    text = format_report(_run())
    assert "Approval rate by team" in text and "Leaver settlement" in text
    assert main(["simulate", "--json"]) == 0
    assert '"year": 2027' in capsys.readouterr().out
    keys = seed(f"sqlite:///{tmp_path / 'demo.db'}", 2027)
    assert len(keys) == 3 and all(k.startswith("lv_") for k in keys.values())
    assert main(["seed", "--db", f"sqlite:///{tmp_path / 'other.db'}"]) == 0
    assert "X-API-Key" in capsys.readouterr().out
