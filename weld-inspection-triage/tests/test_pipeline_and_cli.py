from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from weld_inspection_triage.cli import main
from weld_inspection_triage.config import Settings
from weld_inspection_triage.models import GradientBoosted, HeatInputRule, PenalisedLogistic
from weld_inspection_triage.pipeline import (
    Prepared,
    compare_models,
    drift_experiment,
    inspection_policies,
    prepare,
)


class TestModels:
    def test_the_boosted_model_beats_the_rule_on_the_future(
        self, prepared_medium: Prepared
    ) -> None:
        results = compare_models(prepared_medium, Settings())
        boosted = results["models"]["gradient boosting"]["average_precision"]
        rule = results["models"]["heat input rule"]["average_precision"]
        assert boosted > rule * 1.5
        difference = results["gradient_boosting_minus_rule"]
        assert difference["ci_low"] > 0, "the gap must clear a paired bootstrap interval"

    def test_the_boosted_model_beats_the_defect_rate_itself(
        self, prepared_medium: Prepared
    ) -> None:
        """A model no better than the base rate is a model that has learnt nothing."""
        results = compare_models(prepared_medium, Settings())
        assert results["models"]["gradient boosting"]["average_precision"] > (
            results["defect_rate_test"] * 1.5
        )

    def test_predicting_before_fitting_is_refused(self) -> None:
        with pytest.raises(RuntimeError):
            GradientBoosted().predict_proba(np.zeros((2, 3)))
        with pytest.raises(RuntimeError):
            PenalisedLogistic().predict_proba(np.zeros((2, 3)))

    def test_the_rule_needs_to_know_its_columns(self) -> None:
        with pytest.raises(RuntimeError):
            HeatInputRule().fit(np.zeros((2, 3)), np.zeros(2))

    def test_the_rule_scores_a_weld_outside_its_window_higher(self, prepared: Prepared) -> None:
        rule = HeatInputRule(columns=prepared.matrix.columns).fit(
            prepared.matrix.values[:10], prepared.labels[:10]
        )
        index = prepared.matrix.columns.index("heat_input_kj_mm")
        inside = np.zeros((1, len(prepared.matrix.columns)))
        inside[0, index] = 1.0
        outside = inside.copy()
        outside[0, index] = 4.0
        assert rule.predict_proba(outside)[0] > rule.predict_proba(inside)[0]

    def test_probabilities_stay_probabilities(self, prepared: Prepared) -> None:
        rows = prepared.split.train[:3_000]
        model = GradientBoosted(max_iter=60).fit(
            prepared.matrix.values[rows], prepared.labels[rows]
        )
        scores = model.predict_proba(prepared.matrix.values[prepared.split.test])
        assert scores.min() >= 0.0 and scores.max() <= 1.0


class TestPipeline:
    def test_preparing_splits_the_welds_and_keeps_the_labels(self, prepared: Prepared) -> None:
        sizes = prepared.split.sizes()
        assert sum(sizes.values()) == len(prepared.frame)
        assert prepared.labels.sum() > 0
        assert prepared.matrix.values.shape[0] == len(prepared.frame)

    def test_the_inspection_policy_keeps_its_promise_on_the_future(
        self, prepared: Prepared
    ) -> None:
        settings = Settings()
        results = inspection_policies(prepared, settings)
        controlled = results["controlled"]
        assert controlled["bound"] <= settings.risk.max_miss_rate
        # The promise is about the calibration draw, not a guarantee on every future sample, so
        # this allows a margin: what it must not do is miss by miles.
        assert controlled["test_miss_rate"] <= settings.risk.max_miss_rate * 1.6

    def test_a_stricter_promise_costs_more_inspection(self, prepared: Prepared) -> None:
        results = inspection_policies(prepared, Settings())
        ladder = sorted(results["ladder"], key=lambda rung: rung["max_miss_rate"])
        loads = [rung["test_inspection_rate"] for rung in ladder]
        assert loads == sorted(loads, reverse=True)

    def test_every_policy_in_the_comparison_is_priced(self, prepared: Prepared) -> None:
        results = inspection_policies(prepared, Settings())
        names = {policy["name"] for policy in results["policies"]}
        assert {"inspect everything", "inspect nothing", "risk-controlled"} <= names
        for policy in results["policies"]:
            assert policy["total_cost_gbp"] >= 0

    def test_group_thresholds_cover_the_thickness_bands(self, prepared: Prepared) -> None:
        results = inspection_policies(prepared, Settings())
        bands = {row["band"] for row in results["groups"]}
        assert bands == {"thin (<8mm)", "medium (8-16mm)", "thick (16mm+)"}
        assert all(row["welds"] > 0 for row in results["groups"])

    def test_the_drift_experiment_sees_the_supplier_change(self, prepared: Prepared) -> None:
        results = drift_experiment(prepared, Settings())
        assert results["defect_rate_after"] > results["defect_rate_before"]
        materials = [row["feature"] for row in results["findings"] if row["psi"] >= 0.05]
        assert "wire_feed_m_min" in materials

    def test_the_drift_experiment_reports_both_promise_levels(self, prepared: Prepared) -> None:
        results = drift_experiment(prepared, Settings())
        levels = results["cell_rollout"]["levels"]
        assert len(levels) == 2
        for level in levels:
            assert 0.0 <= level["new_cell_miss_rate"] <= 1.0


class TestCommandLine:
    @pytest.mark.parametrize("command", ["data", "model", "inspect", "drift"])
    def test_each_command_runs_on_a_small_shop(self, command: str, capsys) -> None:
        assert main([command, "--welds", "9000"]) == 0
        assert capsys.readouterr().out.strip()

    def test_the_labels_command_runs_on_a_tiny_budget(self, capsys) -> None:
        assert main(["labels", "--welds", "6000", "--budget", "900", "--seeds", "1"]) == 0
        output = capsys.readouterr().out
        assert "labels to match random" in output

    def test_the_report_writes_charts_and_metrics(self, tmp_path: Path, capsys) -> None:
        assert (
            main(
                [
                    "report",
                    "--welds",
                    "9000",
                    "--budget",
                    "900",
                    "--seeds",
                    "1",
                    "--output",
                    str(tmp_path),
                ]
            )
            == 0
        )
        capsys.readouterr()
        metrics = json.loads((tmp_path / "metrics.json").read_text())
        assert metrics["welds"] == 9_000
        assert "inspection" in metrics and "labelling" in metrics
        charts = sorted(path.name for path in tmp_path.glob("*.png"))
        assert len(charts) == 6
        for chart in tmp_path.glob("*.png"):
            assert chart.stat().st_size < 400_000, f"{chart.name} is too big to commit"

    def test_an_unknown_command_is_refused(self) -> None:
        with pytest.raises(SystemExit):
            main(["polish-the-welds"])


def test_preparing_with_a_different_seed_gives_a_different_shop() -> None:
    settings = Settings().with_welds(4_000)
    first = prepare(settings, seed=11)
    second = prepare(settings, seed=12)
    assert not np.array_equal(first.labels, second.labels)
