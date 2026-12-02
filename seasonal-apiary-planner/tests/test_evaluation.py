"""Unit tests for the evaluation and comparison module (evaluation.py)."""

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from baseline import greedy_baseline
from evaluation import (
    COMPARISON_COLUMNS,
    check_schedule_feasibility,
    compare_algorithms,
    evaluate_schedule,
    run_sample_evaluation,
)
from optimizer import optimize_apiary_schedule
from suitability import calculate_suitability


class TestEvaluation(unittest.TestCase):
    """Tests for feasibility validation, metrics, and Greedy vs DP comparison."""

    @classmethod
    def setUpClass(cls):
        project_dir = Path(__file__).resolve().parent.parent
        data_dir = project_dir / "data"
        cls.locations_df = pd.read_csv(data_dir / "locations.csv")
        cls.flowering_df = pd.read_csv(data_dir / "flowering_calendar.csv")
        cls.std_travel_df = pd.read_csv(data_dir / "travel_matrix.csv", index_col=0)
        cls.road_travel_df = pd.read_csv(data_dir / "travel_matrix_road.csv", index_col=0)
        cls.suitability_df = calculate_suitability(cls.locations_df)

    def test_standard_and_road_comparison_and_objective_consistency(self):
        for label, travel_df in [
            ("standard", self.std_travel_df),
            ("road", self.road_travel_df),
        ]:
            with self.subTest(matrix=label):
                with tempfile.TemporaryDirectory() as tmpdir:
                    out_csv = Path(tmpdir) / f"comparison_{label}.csv"
                    comp_df, schedules = compare_algorithms(
                        suitability_df=self.suitability_df,
                        flowering_df=self.flowering_df,
                        travel_matrix_df=travel_df,
                        output_csv_path=out_csv,
                    )
                    self.assertTrue(out_csv.exists())
                    self.assertEqual(list(comp_df.columns), COMPARISON_COLUMNS)
                    self.assertEqual(len(comp_df), 2)
                    self.assertTrue(comp_df["feasible"].all())
                    self.assertTrue((comp_df["execution_time_sec"] > 0).all())

                    for _, row in comp_df.iterrows():
                        self.assertAlmostEqual(
                            row["total_reward"] - row["total_transition_cost"],
                            row["total_objective_score"],
                            places=5,
                        )

                    # Match direct summary outputs from baseline.py and optimizer.py
                    _, g_sum = greedy_baseline(
                        self.suitability_df, self.flowering_df, travel_df
                    )
                    _, dp_sum = optimize_apiary_schedule(
                        self.suitability_df, self.flowering_df, travel_df
                    )
                    g_row = comp_df.loc[comp_df["algorithm"] == "Greedy Baseline"].iloc[0]
                    dp_row = comp_df.loc[comp_df["algorithm"] == "Dynamic Programming (DP)"].iloc[0]

                    self.assertAlmostEqual(
                        g_row["total_objective_score"], g_sum["total_objective_score"], places=5
                    )
                    self.assertAlmostEqual(
                        dp_row["total_objective_score"], dp_sum["total_objective_score"], places=5
                    )
                    self.assertGreaterEqual(
                        dp_row["total_objective_score"], g_row["total_objective_score"]
                    )
                    self.assertEqual(len(schedules["greedy"]), 12)
                    self.assertEqual(len(schedules["dynamic_programming"]), 12)

    def test_run_sample_evaluation_without_saving(self):
        std_comp, _ = run_sample_evaluation(
            travel_filename="travel_matrix.csv", save_csv=False
        )
        road_comp, _ = run_sample_evaluation(
            travel_filename="travel_matrix_road.csv", save_csv=False
        )
        self.assertTrue(std_comp["feasible"].all())
        self.assertTrue(road_comp["feasible"].all())

    def test_feasibility_rejects_invalid_months_and_incomplete_year(self):
        greedy_df, _ = greedy_baseline(
            self.suitability_df, self.flowering_df, self.std_travel_df
        )

        # Month out of 1..12
        bad_month = greedy_df.copy()
        bad_month.loc[0, "month"] = 13
        ok, issues = check_schedule_feasibility(
            bad_month, self.suitability_df, self.flowering_df, self.std_travel_df
        )
        self.assertFalse(ok)
        self.assertTrue(any("invalid month 13" in msg for msg in issues))

        # Incomplete 10-month schedule when full year is required
        incomplete = greedy_df.iloc[:10].copy()
        ok_inc, issues_inc = check_schedule_feasibility(
            incomplete, self.suitability_df, self.flowering_df, self.std_travel_df
        )
        self.assertFalse(ok_inc)
        self.assertTrue(any("Incomplete" in msg for msg in issues_inc))

    def test_feasibility_rejects_unknown_location_and_bad_distance(self):
        greedy_df, _ = greedy_baseline(
            self.suitability_df, self.flowering_df, self.std_travel_df
        )

        bad_loc = greedy_df.copy()
        bad_loc.loc[2, "location_id"] = "LOC_99"
        ok_loc, issues_loc = check_schedule_feasibility(
            bad_loc, self.suitability_df, self.flowering_df, self.std_travel_df
        )
        self.assertFalse(ok_loc)
        self.assertTrue(any("LOC_99" in msg for msg in issues_loc))

        bad_dist = greedy_df.copy()
        bad_dist.loc[5, "travel_distance"] = 999.0
        ok_dist, issues_dist = check_schedule_feasibility(
            bad_dist, self.suitability_df, self.flowering_df, self.std_travel_df
        )
        self.assertFalse(ok_dist)
        self.assertTrue(any("travel_distance" in msg for msg in issues_dist))

    def test_feasibility_min_stay_with_initial_location(self):
        # 1. Valid schedule constrained by min_stay_months=2 passes feasibility
        valid_df, _ = greedy_baseline(
            self.suitability_df,
            self.flowering_df,
            self.std_travel_df,
            initial_location="LOC_01",
            min_stay_months=2,
        )
        ok_valid, issues_valid = check_schedule_feasibility(
            valid_df,
            self.suitability_df,
            self.flowering_df,
            self.std_travel_df,
            initial_location="LOC_01",
            min_stay_months=2,
        )
        self.assertTrue(ok_valid, msg=f"Unexpected issues: {issues_valid}")

        # 2. Schedule that moves away from initial_location in Month 1 violates min_stay_months=2
        unconstrained_df, _ = greedy_baseline(
            self.suitability_df,
            self.flowering_df,
            self.std_travel_df,
        )
        unconstrained_df.loc[0, "previous_location"] = "LOC_02"
        unconstrained_df.loc[0, "travel_distance"] = float(
            self.std_travel_df.loc["LOC_02", "LOC_01"]
        )
        ok_bad, issues_bad = check_schedule_feasibility(
            unconstrained_df,
            self.suitability_df,
            self.flowering_df,
            self.std_travel_df,
            initial_location="LOC_02",
            min_stay_months=2,
        )
        self.assertFalse(ok_bad)
        self.assertTrue(
            any("0 month(s), below min_stay_months (2)" in msg for msg in issues_bad)
        )

    def test_evaluate_schedule_marks_infeasible_schedule(self):
        greedy_df, _ = greedy_baseline(
            self.suitability_df, self.flowering_df, self.std_travel_df
        )
        broken = greedy_df.iloc[:6].copy()
        metrics = evaluate_schedule(
            "Broken Schedule",
            broken,
            self.suitability_df,
            self.flowering_df,
            self.std_travel_df,
            execution_time_sec=0.001,
        )
        self.assertFalse(metrics["feasible"])
        self.assertTrue(metrics["feasibility_status"].startswith("Infeasible:"))
        self.assertEqual(metrics["num_migrations"], -1)


if __name__ == "__main__":
    unittest.main()
