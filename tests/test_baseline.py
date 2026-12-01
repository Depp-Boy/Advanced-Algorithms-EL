"""Unit tests for the Greedy baseline module (baseline.py)."""

import unittest

import pandas as pd

from baseline import (
    SCHEDULE_COLUMNS,
    calculate_location_score,
    calculate_migrations,
    calculate_travel_cost,
    greedy_baseline,
    run_sample_baseline,
)
from optimizer import optimize_apiary_schedule


class TestBaseline(unittest.TestCase):
    """Tests for Greedy scoring, validation, restrictions, and sample runs."""

    def setUp(self):
        self.suitability_df = pd.DataFrame(
            {
                "location_id": ["A", "B", "C"],
                "suitability_score": [0.80, 0.70, 0.60],
            }
        )
        self.flowering_df = pd.DataFrame(
            [
                {"location_id": "A", "month": 1, "forage_score": 0.90},
                {"location_id": "B", "month": 1, "forage_score": 0.50},
                {"location_id": "C", "month": 1, "forage_score": 0.40},
                {"location_id": "A", "month": 2, "forage_score": 0.40},
                {"location_id": "B", "month": 2, "forage_score": 0.90},
                {"location_id": "C", "month": 2, "forage_score": 0.50},
                {"location_id": "A", "month": 3, "forage_score": 0.30},
                {"location_id": "B", "month": 3, "forage_score": 0.80},
                {"location_id": "C", "month": 3, "forage_score": 0.90},
            ]
        )
        self.travel_df = pd.DataFrame(
            [[0.0, 100.0, 200.0], [100.0, 0.0, 100.0], [200.0, 100.0, 0.0]],
            index=["A", "B", "C"],
            columns=["A", "B", "C"],
        )

    def test_helper_scoring_and_travel_cost(self):
        self.assertAlmostEqual(calculate_location_score(0.9, 0.8, 0.6, 0.4), 0.86)
        self.assertEqual(calculate_travel_cost(None, "A", 0.0, 200.0), 0.0)
        self.assertEqual(calculate_travel_cost("A", "A", 0.0, 200.0), 0.0)
        self.assertAlmostEqual(calculate_travel_cost("A", "B", 100.0, 200.0, 0.2, 0.1), 0.2)
        self.assertAlmostEqual(calculate_travel_cost("A", "B", 0.0, 0.0, 0.2, 0.1), 0.1)

    def test_hand_worked_3x3_example(self):
        schedule_df, summary = greedy_baseline(
            self.suitability_df, self.flowering_df, self.travel_df
        )
        self.assertEqual(list(schedule_df.columns), SCHEDULE_COLUMNS)
        self.assertEqual(schedule_df["location_id"].tolist(), ["A", "B", "B"])
        self.assertIsNone(schedule_df.loc[0, "previous_location"])
        self.assertAlmostEqual(summary["total_objective_score"], 2.24)
        self.assertAlmostEqual(summary["total_travel_distance"], 100.0)
        self.assertEqual(summary["num_migrations"], 1)
        self.assertEqual(calculate_migrations(schedule_df), 1)

    def test_sample_dataset_standard_and_road(self):
        std_df, std_sum = run_sample_baseline(travel_filename="travel_matrix.csv")
        self.assertEqual(len(std_df), 12)
        self.assertAlmostEqual(std_sum["total_objective_score"], 9.038884, places=5)
        self.assertAlmostEqual(std_sum["total_travel_distance"], 242.0)
        self.assertEqual(std_sum["num_migrations"], 2)

        road_df, road_sum = run_sample_baseline(travel_filename="travel_matrix_road.csv")
        self.assertEqual(len(road_df), 12)
        self.assertAlmostEqual(road_sum["total_objective_score"], 9.017913, places=5)
        self.assertAlmostEqual(road_sum["total_travel_distance"], 342.2688, places=4)
        self.assertEqual(road_sum["num_migrations"], 2)

    def test_asymmetric_travel_matrix_uses_directional_lookup(self):
        asym_travel = pd.DataFrame(
            [[0.0, 10.0, 200.0], [190.0, 0.0, 10.0], [200.0, 190.0, 0.0]],
            index=["A", "B", "C"],
            columns=["A", "B", "C"],
        )
        schedule_df, summary = greedy_baseline(
            self.suitability_df, self.flowering_df, asym_travel
        )
        # Month 2 moves A -> B using d(A, B) = 10 km, not d(B, A) = 190 km
        self.assertEqual(schedule_df["location_id"].iloc[:2].tolist(), ["A", "B"])
        self.assertAlmostEqual(schedule_df.loc[1, "travel_distance"], 10.0)
        self.assertGreater(summary["total_objective_score"], 0.0)

    def test_greedy_can_be_suboptimal_vs_dp(self):
        # Staying at A wins Month 1, while B is slightly worse in Month 1 but pays off later
        suit = pd.DataFrame({"location_id": ["A", "B"], "suitability_score": [0.5, 0.5]})
        flow = pd.DataFrame(
            [
                {"location_id": "A", "month": 1, "forage_score": 0.90},
                {"location_id": "B", "month": 1, "forage_score": 0.50},
                {"location_id": "A", "month": 2, "forage_score": 0.60},
                {"location_id": "B", "month": 2, "forage_score": 0.90},
                {"location_id": "A", "month": 3, "forage_score": 0.10},
                {"location_id": "B", "month": 3, "forage_score": 0.90},
            ]
        )
        trav = pd.DataFrame([[0.0, 100.0], [100.0, 0.0]], index=["A", "B"], columns=["A", "B"])
        _, greedy_sum = greedy_baseline(suit, flow, trav, lambda_distance=0.2, lambda_migration=0.1)
        _, dp_sum = optimize_apiary_schedule(
            suit, flow, trav, lambda_distance=0.2, lambda_migration=0.1
        )
        self.assertLessEqual(greedy_sum["total_objective_score"], dp_sum["total_objective_score"])

    def test_invalid_months_rejected(self):
        bad_month_high = self.flowering_df.copy()
        bad_month_high.loc[bad_month_high["month"] == 3, "month"] = 13
        with self.assertRaises(ValueError):
            greedy_baseline(self.suitability_df, bad_month_high, self.travel_df)

        bad_month_zero = self.flowering_df.copy()
        bad_month_zero.loc[bad_month_zero["month"] == 1, "month"] = 0
        with self.assertRaises(ValueError):
            greedy_baseline(self.suitability_df, bad_month_zero, self.travel_df)

        gap_month = self.flowering_df[self.flowering_df["month"] != 2].copy()
        with self.assertRaises(ValueError):
            greedy_baseline(self.suitability_df, gap_month, self.travel_df)

    def test_missing_and_mismatched_locations_rejected(self):
        missing_loc = self.suitability_df.iloc[:-1].copy()
        with self.assertRaises(ValueError):
            greedy_baseline(missing_loc, self.flowering_df, self.travel_df)

        with self.assertRaises(ValueError):
            greedy_baseline(
                self.suitability_df, self.flowering_df, self.travel_df, initial_location="UNKNOWN"
            )

        bad_forage = self.flowering_df.copy()
        bad_forage.loc[0, "forage_score"] = float("nan")
        with self.assertRaises(ValueError):
            greedy_baseline(self.suitability_df, bad_forage, self.travel_df)

    def test_invalid_travel_distances_rejected(self):
        neg_travel = self.travel_df.copy()
        neg_travel.loc["A", "B"] = -5.0
        with self.assertRaises(ValueError):
            greedy_baseline(self.suitability_df, self.flowering_df, neg_travel)

        nonzero_diag = self.travel_df.copy()
        nonzero_diag.loc["A", "A"] = 1.0
        with self.assertRaises(ValueError):
            greedy_baseline(self.suitability_df, self.flowering_df, nonzero_diag)

    def test_travel_matrix_with_location_id_column(self):
        col_travel = self.travel_df.reset_index().rename(columns={"index": "location_id"})
        schedule_df, summary = greedy_baseline(
            self.suitability_df, self.flowering_df, col_travel
        )
        self.assertAlmostEqual(summary["total_objective_score"], 2.24)
        self.assertEqual(len(schedule_df), 3)

    def test_min_stay_months_respects_initial_location_as_pre_month_1(self):
        flow_prefer_b = self.flowering_df.copy()
        flow_prefer_b.loc[(flow_prefer_b["location_id"] == "A") & (flow_prefer_b["month"] == 1), "forage_score"] = 0.1
        flow_prefer_b.loc[(flow_prefer_b["location_id"] == "B") & (flow_prefer_b["month"] == 1), "forage_score"] = 0.99
        schedule_df, _ = greedy_baseline(
            self.suitability_df,
            flow_prefer_b,
            self.travel_df,
            initial_location="A",
            min_stay_months=2,
        )
        # Must stay at A for Months 1 and 2 before moving in Month 3
        self.assertEqual(schedule_df["location_id"].tolist()[:2], ["A", "A"])


if __name__ == "__main__":
    unittest.main()
