from workforce_pay_gap_bi import cli, dashboard, validation
from workforce_pay_gap_bi.security import USERS


def test_every_validation_check_passes_on_a_fresh_build(con, data):
    checks = validation.run_all(con, data)
    assert len(checks) >= 12
    assert [c.name for c in checks if not c.passed] == []


def test_validation_catches_a_broken_scd2(tiny_con, tiny):
    tiny_con.execute(
        "UPDATE dim_employee SET valid_to = valid_to + INTERVAL 3 DAY "
        "WHERE employee_id = 5 AND NOT is_current"
    )
    failed = [c.name for c in validation.structural(tiny_con) if not c.passed]
    assert "SCD2 versions are contiguous and never overlap" in failed


def test_dashboard_pages_follow_permissions(con, tmp_path):
    exec_pages = dashboard.build_dashboard(con, USERS["exec.ceo"], tmp_path / "ceo")
    mgr_pages = dashboard.build_dashboard(con, USERS["mgr.calder-park"], tmp_path / "mgr")
    assert {p.name for p in exec_pages} - {p.name for p in mgr_pages} == {"pay-gap.html"}
    index = (tmp_path / "mgr" / "index.html").read_text()
    assert "Calder Park DC" in index and "pay-gap.html" not in index
    assert "Regulations 2017" in (tmp_path / "ceo" / "pay-gap.html").read_text()


def test_readme_charts_are_written(con, tmp_path):
    paths = dashboard.readme_charts(con, USERS["exec.ceo"], tmp_path)
    assert len(paths) == 6 and all(p.stat().st_size > 5_000 for p in paths)


def test_cli_metrics_and_permission_errors(capsys):
    assert cli.main(["--scale", "0.2", "metrics", "headcount", "--by", "division"]) == 0
    assert "Technology" in capsys.readouterr().out
    code = cli.main(["--scale", "0.2", "metrics", "median_hourly_pay", "--as", "mgr.calder-park"])
    assert code == 2
    assert "may not see pay" in capsys.readouterr().err


def test_cli_validate_returns_success(capsys):
    assert cli.main(["--scale", "0.3", "validate"]) == 0
    assert "checks passed" in capsys.readouterr().out
