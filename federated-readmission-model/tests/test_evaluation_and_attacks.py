from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from federated_readmission.attacks import membership_attack, reconstruct_patient, similarity
from federated_readmission.cli import main
from federated_readmission.evaluation import (
    auroc,
    auroc_difference,
    calibration_error,
    capture_rate,
    fit_recalibration,
)
from federated_readmission.experiments import run_attacks, score_trust, train_everything
from federated_readmission.model import sigmoid


def test_auroc_counts_pairs_and_halves_ties(rng):
    y, score = (rng.uniform(size=60) < 0.4).astype(float), rng.integers(0, 6, 60).astype(float)
    pairs = [(a > b) + 0.5 * (a == b) for a in score[y == 1] for b in score[y == 0]]
    assert auroc(y, score) == pytest.approx(np.mean(pairs))
    assert np.isnan(auroc(np.ones(3), np.arange(3)))


def test_capture_rate():
    y = np.array([1, 0, 0, 0, 1, 0, 0, 0, 0, 0], dtype=float)
    assert capture_rate(y, np.arange(10, 0, -1), 0.1) == 0.5
    assert capture_rate(y, np.zeros(10), 0.2) == pytest.approx(0.2)  # all tied: a random pick


def test_recalibration_undoes_a_known_distortion(rng):
    logits = rng.normal(-1.5, 1, 40_000)
    y = (rng.uniform(size=len(logits)) < sigmoid(logits)).astype(float)
    slope, intercept = fit_recalibration(y, 2 * logits + 1)
    assert (slope, intercept) == pytest.approx((0.5, -0.5), abs=0.05)
    adjusted = sigmoid(slope * (2 * logits + 1) + intercept)
    assert calibration_error(y, adjusted) < 0.01


def test_recalibration_leaves_tiny_trusts_nearly_alone():
    slope, intercept = fit_recalibration(np.array([1.0]), np.array([-2.0]))
    assert (slope, intercept) == pytest.approx((1, 0), abs=0.15)


def test_a_model_does_not_beat_itself(rng):
    y, score = (rng.uniform(size=300) < 0.3).astype(float), rng.normal(size=300)
    same = auroc_difference(y, score, score, draws=50)
    assert same.estimate == same.low == same.high == 0
    assert not same.clear
    assert auroc_difference(y, y + 0.1 * score, score, draws=50).clear


def test_a_bare_gradient_gives_the_patient_away(model, sites, rng):
    params = rng.normal(0, 0.3, model.size)
    site = sites[0]
    for row in range(20):
        gradient = model.patient_gradients(params, site.x[[row]], site.y[[row]])[0]
        found = reconstruct_patient(model, gradient)
        np.testing.assert_allclose(found.record, site.x[row], atol=1e-9)
        assert found.readmitted == bool(site.y[row])


def test_similarity_of_nothing_is_zero():
    assert similarity(np.arange(4.0), np.zeros(4)) == 0


def test_membership_attack_finds_a_memorised_group(model, sites, rng):
    x, y = sites[0].x[:200], sites[0].y[:200]
    others = sites[0].x[200:400], sites[0].y[200:400]
    reference = np.zeros(model.size)
    params = rng.normal(0, 0.1, model.size)
    for _ in range(3000):
        params -= 0.5 * model.gradient(params, x, y)
    caught = membership_attack(model, params, reference, (x, y), others)
    ignorant = membership_attack(model, reference, reference, (x, y), others)
    assert caught.auc > 0.65
    assert ignorant.auc == 0.5


def test_everything_end_to_end(config, network):
    trained = train_everything(config, (1.0,))
    table = score_trust(trained, network.members[0])
    assert set(table["method"]) == {
        "Points score",
        "Federated",
        "Pooled records",
        "Private, epsilon 1",
        "Each trust alone",
    }
    assert table["auroc"].between(0.4, 0.9).all()
    newcomer = score_trust(trained, network.joiners[0])
    assert "Each trust alone" not in set(newcomer["method"])

    report = run_attacks(trained, config, patients=30)
    assert report.exact > 0.999
    assert abs(report.masked) < 0.25
    assert abs(report.noisy) < 0.25
    assert len(report.membership) == 4


def test_command_line(tmp_path, capsys):
    out = str(tmp_path)
    assert main(["--scale", "0.05", "compare", "--seeds", "2", "--workers", "1", "--out", out]) == 0
    assert "Federated" in capsys.readouterr().out
    assert len(pd.read_csv(tmp_path / "gains.csv")) == 12
    assert main(["--scale", "0.05", "figures", "--results", out, "--out", out]) == 0
    assert len(list(tmp_path.glob("*.png"))) == 4
    assert main(["--scale", "0.05", "secure", "--rounds", "2"]) == 0
    assert "bit for bit: yes" in capsys.readouterr().out
    assert main(["privacy"]) == 0
    assert main(["figures", "--results", str(tmp_path / "nowhere"), "--out", out]) == 1
    assert "error" in capsys.readouterr().err
