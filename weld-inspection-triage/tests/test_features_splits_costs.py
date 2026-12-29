from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from weld_inspection_triage.config import RiskSettings, Settings, SplitSettings
from weld_inspection_triage.costs import cheapest_threshold, compare_policies, cost_of_policy
from weld_inspection_triage.data import FEATURE_COLUMNS
from weld_inspection_triage.drift import (
    compare_periods,
    kolmogorov_smirnov,
    population_stability_index,
)
from weld_inspection_triage.evaluation import (
    bootstrap_interval,
    calibration_report,
    lift_at_budget,
    paired_bootstrap_difference,
    score_pair,
)
from weld_inspection_triage.features import FORBIDDEN_COLUMNS, FeatureBuilder
from weld_inspection_triage.splits import batch_groups, temporal_split


class TestFeatures:
    def test_no_label_column_can_reach_the_matrix(self, welds: pd.DataFrame) -> None:
        builder = FeatureBuilder().fit(welds)
        assert not FORBIDDEN_COLUMNS.intersection(builder.columns)

    def test_transform_before_fit_is_refused(self, welds: pd.DataFrame) -> None:
        with pytest.raises(RuntimeError):
            FeatureBuilder().transform(welds)

    def test_the_matrix_has_no_missing_values(self, welds: pd.DataFrame) -> None:
        matrix = FeatureBuilder().fit_transform(welds)
        assert not np.isnan(matrix.values).any()
        assert matrix.values.shape[0] == len(welds)
        assert matrix.values.shape[1] == len(matrix.columns)

    def test_a_dropout_is_filled_with_the_training_median_and_flagged(self) -> None:
        frame = pd.DataFrame(
            {
                "weld_id": [0, 1, 2],
                "gas_flow_l_min": [10.0, 20.0, np.nan],
                "machine_id": ["0", "0", "1"],
                "joint_type": ["butt", "butt", "fillet"],
                "wire_supplier": ["Harlow", "Harlow", "Harlow"],
                "shift": ["early", "late", "early"],
            }
        )
        for column in FEATURE_COLUMNS:
            if column not in frame:
                frame[column] = [1.0, 2.0, 3.0]
        matrix = FeatureBuilder().fit_transform(frame)
        gas_index = matrix.columns.index("gas_flow_l_min")
        flag_index = matrix.columns.index("gas_flow_l_min_missing")
        assert matrix.values[2, gas_index] == pytest.approx(15.0)
        assert matrix.values[2, flag_index] == 1.0
        assert matrix.values[0, flag_index] == 0.0

    def test_a_stuck_channel_is_flagged(self, welds: pd.DataFrame) -> None:
        matrix = FeatureBuilder().fit_transform(welds)
        stuck = matrix.values[:, matrix.columns.index("sensor_stuck")]
        assert stuck.sum() == float((welds["current_a"] <= 0).sum())

    def test_a_category_unseen_in_training_simply_scores_zero(self, welds: pd.DataFrame) -> None:
        """A seventh welding cell arriving next month must not crash the pipeline."""
        builder = FeatureBuilder().fit(welds[welds["machine_id"] != "5"])
        matrix = builder.transform(welds)
        assert "machine_id=5" not in builder.columns
        assert matrix.values.shape[1] == len(builder.columns)

    def test_subsetting_keeps_rows_and_ids_together(self, welds: pd.DataFrame) -> None:
        matrix = FeatureBuilder().fit_transform(welds)
        rows = np.array([3, 7, 11])
        subset = matrix.subset(rows)
        assert len(subset) == 3
        assert np.array_equal(subset.weld_ids, matrix.weld_ids[rows])


class TestSplits:
    def test_the_test_set_is_strictly_later_than_the_training_set(
        self, welds: pd.DataFrame
    ) -> None:
        split = temporal_split(welds, SplitSettings())
        months = welds["month_index"].to_numpy()
        assert months[split.test].min() > months[split.train].max() - 1
        assert months[split.train].max() < months[split.test].min()

    def test_no_batch_appears_in_both_training_and_calibration(self, welds: pd.DataFrame) -> None:
        split = temporal_split(welds, SplitSettings())
        train_batches = set(batch_groups(welds, split.train).tolist())
        calibration_batches = set(batch_groups(welds, split.calibration).tolist())
        assert not train_batches & calibration_batches

    def test_the_three_parts_cover_every_weld_exactly_once(self, welds: pd.DataFrame) -> None:
        split = temporal_split(welds, SplitSettings())
        combined = np.concatenate([split.train, split.calibration, split.test])
        assert np.array_equal(np.sort(combined), np.arange(len(welds)))

    def test_calibration_gets_roughly_the_share_it_was_asked_for(self, welds: pd.DataFrame) -> None:
        split = temporal_split(welds, SplitSettings(calibration_share=0.3))
        history = split.train.size + split.calibration.size
        assert split.calibration.size / history == pytest.approx(0.3, abs=0.05)


class TestCosts:
    def test_inspecting_everything_costs_inspections_and_nothing_else(self) -> None:
        labels = np.array([0, 1, 0, 1])
        cost = cost_of_policy("all", np.ones(4, dtype=bool), labels, RiskSettings())
        assert cost.defects_missed == 0
        assert cost.escape_cost_gbp == 0.0
        assert cost.total_cost_gbp == pytest.approx(4 * RiskSettings().inspection_cost_gbp)

    def test_inspecting_nothing_costs_every_escape(self) -> None:
        labels = np.array([0, 1, 0, 1])
        cost = cost_of_policy("none", np.zeros(4, dtype=bool), labels, RiskSettings())
        assert cost.miss_rate == 1.0
        assert cost.total_cost_gbp == pytest.approx(2 * RiskSettings().escape_cost_gbp)

    def test_the_cheapest_threshold_is_at_least_as_cheap_as_the_extremes(
        self, scores_and_labels: tuple[np.ndarray, np.ndarray]
    ) -> None:
        scores, labels = scores_and_labels
        settings = RiskSettings()
        _, cheapest = cheapest_threshold(scores, labels, settings)
        everything = cost_of_policy("all", np.ones_like(labels, dtype=bool), labels, settings)
        nothing = cost_of_policy("none", np.zeros_like(labels, dtype=bool), labels, settings)
        assert cheapest.total_cost_gbp <= everything.total_cost_gbp
        assert cheapest.total_cost_gbp <= nothing.total_cost_gbp

    def test_the_comparison_table_names_every_policy(
        self, scores_and_labels: tuple[np.ndarray, np.ndarray]
    ) -> None:
        scores, labels = scores_and_labels
        policies = [
            cost_of_policy(
                "inspect everything", np.ones_like(labels, dtype=bool), labels, RiskSettings()
            ),
            cost_of_policy("half", scores >= np.median(scores), labels, RiskSettings()),
        ]
        table = compare_policies(policies)
        assert "inspect everything" in table and "half" in table


class TestEvaluation:
    def test_a_perfect_ranking_scores_one(self) -> None:
        labels = np.array([0, 0, 1, 1])
        assert score_pair(labels, np.array([0.1, 0.2, 0.8, 0.9]))[1] == pytest.approx(1.0)

    def test_one_class_gives_no_score_rather_than_a_misleading_one(self) -> None:
        labels = np.zeros(10, dtype=int)
        assert np.isnan(score_pair(labels, np.linspace(0, 1, 10))[0])

    def test_the_bootstrap_interval_contains_the_estimate(
        self, scores_and_labels: tuple[np.ndarray, np.ndarray]
    ) -> None:
        scores, labels = scores_and_labels
        point, low, high = bootstrap_interval(labels, scores, draws=80, seed=0)
        assert low <= point <= high

    def test_a_model_compared_with_itself_has_no_difference(
        self, scores_and_labels: tuple[np.ndarray, np.ndarray]
    ) -> None:
        scores, labels = scores_and_labels
        point, low, high = paired_bootstrap_difference(labels, scores, scores, draws=60)
        assert point == pytest.approx(0.0)
        assert low == pytest.approx(0.0) and high == pytest.approx(0.0)

    def test_calibration_bins_cover_every_weld(
        self, scores_and_labels: tuple[np.ndarray, np.ndarray]
    ) -> None:
        scores, labels = scores_and_labels
        report = calibration_report(labels, scores, bins=10)
        assert sum(row["welds"] for row in report.bins) == labels.size
        assert 0.0 <= report.expected_calibration_error <= 1.0
        assert 0.0 <= report.brier <= 1.0

    def test_lift_at_a_budget_is_between_the_budget_and_one(
        self, scores_and_labels: tuple[np.ndarray, np.ndarray]
    ) -> None:
        scores, labels = scores_and_labels
        caught = lift_at_budget(labels, scores, 0.2)
        assert 0.2 <= caught <= 1.0


class TestDrift:
    def test_no_drift_between_a_sample_and_itself(self) -> None:
        rng = np.random.default_rng(0)
        values = rng.normal(size=4_000)
        assert population_stability_index(values, values) == pytest.approx(0.0, abs=1e-9)
        assert kolmogorov_smirnov(values, values) == pytest.approx(0.0, abs=1e-9)

    def test_a_shifted_sample_is_flagged(self) -> None:
        rng = np.random.default_rng(0)
        before = rng.normal(size=4_000)
        after = rng.normal(loc=1.0, size=4_000)
        assert population_stability_index(before, after) > 0.2
        assert kolmogorov_smirnov(before, after) > 0.1

    def test_findings_come_back_worst_first(self) -> None:
        rng = np.random.default_rng(0)
        before = rng.normal(size=(2_000, 3))
        after = before.copy()
        after[:, 1] += 1.5
        findings = compare_periods(before, after, ("a", "b", "c"))
        assert findings[0].feature == "b"
        assert findings[0].is_material
        assert not findings[-1].is_material


def test_settings_can_be_resized() -> None:
    settings = Settings().with_welds(1_234)
    assert settings.data.welds == 1_234
    assert Settings().data.welds != 1_234
