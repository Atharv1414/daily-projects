import io

from loyalty_data_erasure.cli import main


def test_the_whole_job_from_the_command_line(tmp_path, monkeypatch, capsys):
    lake = ["--lake", str(tmp_path / "lake")]

    def run(*args, typed=""):
        monkeypatch.setattr("sys.stdin", io.StringIO(typed))
        code = main([*lake, *args])
        return code, capsys.readouterr()

    assert run("generate", "--people", "60", "--months", "1")[0] == 0
    first = (tmp_path / "lake/landing/2025-01/tickets.jsonl").read_text().split('"email": "')[1]
    email = first.split('"')[0]
    assert run("load")[0] == 0
    code, out = run("access", "email", typed=email)
    assert code == 0 and email.strip().lower() in out.out.lower()
    code, out = run("receive", "email", "--received-on", "2026-01-19", typed=email)
    assert (code, out.out) == (0, "request 1, due 2026-02-19, received\n")
    assert run("shred", "1")[1].out == "request 1: shredded\n"
    assert "nothing left" in run("sweep")[1].out
    code, out = run("access", "email", typed=email)
    assert code == 2 and "No live subject" in out.err
    certificate = next((tmp_path / "lake/certificates").iterdir())
    assert run("check-certificate", str(certificate))[1].out == "genuine\n"


def test_a_bad_identifier_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("not an email"))
    assert main(["--lake", str(tmp_path / "lake"), "receive", "email"]) == 2
    assert "not a valid email" in capsys.readouterr().err
