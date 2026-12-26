from __future__ import annotations

import pytest

from probate_case_agent.cli import main


def test_demo_tells_the_story(capsys):
    assert main(["demo", "over the nil-rate band"]) == 0
    out = capsys.readouterr().out
    assert "offline demo" in out
    assert "Paid £30,000 to HM Revenue & Customs" in out
    assert "applied after 18 days, 0 crashes" in out


def test_demo_with_a_power_cut(capsys):
    assert main(["demo", "--crash-at", "30", "44"]) == 0
    assert "2 crashes" in capsys.readouterr().out


def test_an_unknown_case_lists_the_known_ones(capsys):
    assert main(["demo", "nonsense"]) == 2
    assert "home to the children" in capsys.readouterr().out


@pytest.mark.parametrize("command", ["eval", "slips"])
def test_measurements_pass(command, capsys):
    assert main([command]) == 0
    assert "WRONG" not in capsys.readouterr().out
