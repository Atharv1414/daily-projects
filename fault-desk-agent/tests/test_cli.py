import pytest

from fault_desk_agent.cli import main


def test_demo_solves_the_case_and_says_it_is_offline(capsys):
    assert main(["demo", "backhaul down"]) == 0
    text = capsys.readouterr().out
    assert "offline demo" in text
    assert "switch_to_protection_path" in text


def test_eval_passes_and_prints_all_four_parts(capsys):
    assert main(["eval"]) == 0
    text = capsys.readouterr().out
    assert "26/26" in text
    assert "40 of 40" in text


def test_check_tools_agrees_with_the_committed_review(capsys):
    assert main(["check-tools"]) == 0
    assert "0 held back" in capsys.readouterr().out


def test_find_shows_the_risk(capsys):
    assert main(["find", "send", "a", "generator"]) == 0
    assert "major" in capsys.readouterr().out


def test_an_unknown_case_lists_the_real_ones():
    with pytest.raises(SystemExit, match="certificate expired"):
        main(["demo", "gremlins"])
