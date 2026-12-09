from council_reply_autocomplete.cli import main


def test_demo_without_models_explains_what_to_do(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("REPLY_ARTIFACTS", str(tmp_path / "none"))
    assert main(["demo"]) == 1
    assert "reply-autocomplete train" in capsys.readouterr().err


def test_evaluate_quick_writes_metrics_and_charts(tmp_path, monkeypatch):
    """End to end on random weights: proves the pipeline, not the numbers."""
    from council_reply_autocomplete.config import DRAFT, TARGET
    from council_reply_autocomplete.engine import TinyGPT

    art = tmp_path / "art"
    art.mkdir()
    TinyGPT.random(TARGET, seed=1, scale=0.02).save(art / "target.npz")
    TinyGPT.random(DRAFT, seed=2, scale=0.02).save(art / "draft.npz")
    monkeypatch.setenv("REPLY_ARTIFACTS", str(art))
    from council_reply_autocomplete import experiment

    monkeypatch.setattr(
        experiment, "first_token_distribution_check", lambda *a, **k: {"skipped": True}
    )
    m = experiment.evaluate_all(
        art, tmp_path / "reports", replies_typing=2, replies_speed=2, log=lambda *_: None
    )
    assert (tmp_path / "reports" / "metrics.json").exists()
    assert (tmp_path / "reports" / "speed.png").exists()
    assert all(r["identical_to_greedy"] == 1.0 for r in m["speed"][1:])
