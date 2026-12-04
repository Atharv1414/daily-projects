from policy_wording_rag.cli import main


def test_ask_prints_answer_and_checked_citation(capsys):
    assert main(["ask", "What is the escape of water excess on 2 March 2025?"]) == 0
    out = capsys.readouterr().out
    assert "[answer]" in out and "£500" in out and "checked" in out


def test_ask_reads_markdown_wordings(tmp_path, capsys):
    assert main(["corpus", "--out", str(tmp_path)]) == 0
    assert (
        main(
            [
                "ask",
                "--wording-dir",
                str(tmp_path),
                "What is the most you will pay for any one bicycle on 1 June 2026?",
            ]
        )
        == 0
    )
    assert "£750" in capsys.readouterr().out
