"""Unit tests for the Dynamic Programming migration optimizer (optimizer.py)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

# Ensure the project root is importable when running tests from any working directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from optimizer import SCHEDULE_COLUMNS, optimize_apiary_schedule


def build_hand_verifiable_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return the 3-location, 3-month synthetic example from optimizer_design.md."""
    suitability_df = pd.DataFrame(
        {
            "location_id": ["A", "B", "C"],
            "suitability_score": [0.80, 0.70, 0.60],
        }
    )
    flowering_df = pd.DataFrame(
        {
            "location_id": ["A", "B", "C", "A", "B", "C", "A", "B", "C"],
            "month": [1, 1, 1, 2, 2, 2, 3, 3, 3],
            "forage_score": [0.90, 0.50, 0.40, 0.40, 0.90, 0.50, 0.30, 0.80, 0.90],
        }
    )
    travel_matrix_df = pd.DataFrame(
        [
            [0.0, 100.0, 200.0],
            [100.0, 0.0, 100.0],
            [200.0, 100.0, 0.0],
        ],
        index=["A", "B", "C"],
        columns=["A", "B", "C"],
    )
    return suitability_df, flowering_df, travel_matrix_df


class TestOptimizeApiarySchedule(unittest.TestCase):
    """Comprehensive tests covering correctness, edge cases, tie-breaking, and validation."""

    def test_hand_verifiable_example_matches_design_doc(self) -> None:
        """Verify the 3x3 example produces sequence A -> B -> B and score 2.24."""
        suitability_df, flowering_df, travel_matrix_df = build_hand_verifiable_inputs()

        schedule_df, summary = optimize_apiary_schedule(
            suitability_df=suitability_df,
            flowering_df=flowering_df,
            travel_matrix_df=travel_matrix_df,
            alpha=0.6,
            beta=0.4,
            lambda_distance=0.20,
            lambda_migration=0.10,
            initial_location=None,
        )

        self.assertEqual(list(schedule_df.columns), SCHEDULE_COLUMNS)
        self.assertEqual(schedule_df["month"].tolist(), [1, 2, 3])
        self.assertEqual(schedule_df["location_id"].tolist(), ["A", "B", "B"])

        # Month-by-month checks matching optimizer_design.md Section 10.5
        expected_forage = [0.90, 0.90, 0.80]
        expected_suitability = [0.80, 0.70, 0.70]
        expected_rewards = [0.86, 0.82, 0.76]
        expected_prev = [None, "A", "B"]
        expected_distances = [0.0, 100.0, 0.0]
        expected_costs = [0.00, 0.20, 0.00]
        expected_cumulative = [0.86, 1.48, 2.24]

        for idx in range(3):
            self.assertAlmostEqual(schedule_df.loc[idx, "forage_score"], expected_forage[idx], places=9)
            self.assertAlmostEqual(
                schedule_df.loc[idx, "suitability_score"], expected_suitability[idx], places=9
            )
            self.assertAlmostEqual(
                schedule_df.loc[idx, "monthly_reward"], expected_rewards[idx], places=9
            )
            self.assertEqual(schedule_df.loc[idx, "previous_location"], expected_prev[idx])
            self.assertAlmostEqual(
                schedule_df.loc[idx, "travel_distance"], expected_distances[idx], places=9
            )
            self.assertAlmostEqual(
                schedule_df.loc[idx, "transition_cost"], expected_costs[idx], places=9
            )
            self.assertAlmostEqual(
                schedule_df.loc[idx, "cumulative_score"], expected_cumulative[idx], places=9
            )

        # Summary dictionary checks
        self.assertAlmostEqual(summary["total_reward"], 2.44, places=9)
        self.assertAlmostEqual(summary["total_transition_cost"], 0.20, places=9)
        self.assertAlmostEqual(summary["total_objective_score"], 2.24, places=9)
        self.assertAlmostEqual(
            summary["total_objective_score"],
            summary["total_reward"] - summary["total_transition_cost"],
            places=12,
        )
        self.assertAlmostEqual(summary["total_travel_distance"], 100.0, places=9)
        self.assertEqual(summary["num_migrations"], 1)

    def test_single_candidate_location(self) -> None:
        """One candidate location stays put for all months with zero transition cost."""
        suitability_df = pd.DataFrame({"location_id": ["ONLY"], "suitability_score": [0.75]})
        flowering_df = pd.DataFrame(
            {
                "location_id": ["ONLY", "ONLY", "ONLY"],
                "month": [1, 2, 3],
                "forage_score": [0.5, 0.8, 0.6],
            }
        )
        travel_matrix_df = pd.DataFrame([[0.0]], index=["ONLY"], columns=["ONLY"])

        schedule_df, summary = optimize_apiary_schedule(
            suitability_df, flowering_df, travel_matrix_df
        )

        self.assertEqual(schedule_df["location_id"].tolist(), ["ONLY", "ONLY", "ONLY"])
        self.assertEqual(summary["num_migrations"], 0)
        self.assertAlmostEqual(summary["total_transition_cost"], 0.0, places=12)
        self.assertAlmostEqual(summary["total_travel_distance"], 0.0, places=12)
        expected_total = sum(0.6 * f + 0.4 * 0.75 for f in [0.5, 0.8, 0.6])
        self.assertAlmostEqual(summary["total_objective_score"], expected_total, places=9)

    def test_equal_forage_scores(self) -> None:
        """When forage is identical everywhere, optimizer stays at highest-suitability site."""
        suitability_df = pd.DataFrame(
            {"location_id": ["L1", "L2", "L3"], "suitability_score": [0.5, 0.9, 0.7]}
        )
        flowering_df = pd.DataFrame(
            {
                "location_id": ["L1", "L2", "L3"] * 3,
                "month": [1, 1, 1, 2, 2, 2, 3, 3, 3],
                "forage_score": [0.6] * 9,
            }
        )
        travel_matrix_df = pd.DataFrame(
            [[0, 50, 100], [50, 0, 50], [100, 50, 0]],
            index=["L1", "L2", "L3"],
            columns=["L1", "L2", "L3"],
        )

        schedule_df, summary = optimize_apiary_schedule(
            suitability_df, flowering_df, travel_matrix_df
        )

        self.assertEqual(schedule_df["location_id"].tolist(), ["L2", "L2", "L2"])
        self.assertEqual(summary["num_migrations"], 0)

    def test_equal_suitability_scores(self) -> None:
        """When suitability is equal, decisions are driven by forage vs. transition costs."""
        suitability_df = pd.DataFrame(
            {"location_id": ["X", "Y"], "suitability_score": [0.5, 0.5]}
        )
        flowering_df = pd.DataFrame(
            {
                "location_id": ["X", "Y", "X", "Y"],
                "month": [1, 1, 2, 2],
                "forage_score": [1.0, 0.0, 0.0, 1.0],
            }
        )
        travel_matrix_df = pd.DataFrame(
            [[0.0, 50.0], [50.0, 0.0]], index=["X", "Y"], columns=["X", "Y"]
        )

        # Reward jump from switching in Month 2 is 0.6 * 1.0 = 0.60 > cost (0.20 + 0.10 = 0.30)
        schedule_df, summary = optimize_apiary_schedule(
            suitability_df,
            flowering_df,
            travel_matrix_df,
            alpha=0.6,
            beta=0.4,
            lambda_distance=0.2,
            lambda_migration=0.1,
        )
        self.assertEqual(schedule_df["location_id"].tolist(), ["X", "Y"])
        self.assertEqual(summary["num_migrations"], 1)
        # Month 1 reward: 0.6*1 + 0.4*0.5 = 0.80; Month 2 reward: 0.80; Cost: 0.30 -> Net: 1.30
        self.assertAlmostEqual(summary["total_objective_score"], 1.30, places=9)

    def test_initial_location_supplied(self) -> None:
        """Supplying initial_location charges Month 1 transition if moving away."""
        suitability_df, flowering_df, travel_matrix_df = build_hand_verifiable_inputs()

        # Starting at C: moving C -> A costs 0.30, C -> B costs 0.20, staying at C costs 0.00.
        # Month 1 DP: A = 0.86 - 0.30 = 0.56, B = 0.58 - 0.20 = 0.38, C = 0.48 - 0.00 = 0.48.
        # Month 2 DP:
        #   A: 0.56 + max(0.56-0, 0.38-0.20, 0.48-0.30) = 0.56 + 0.56 = 1.12 (prev A)
        #   B: 0.82 + max(0.56-0.20, 0.38-0, 0.48-0.20) = 0.82 + 0.38 = 1.20 (prev B)
        #   C: 0.54 + max(0.56-0.30, 0.38-0.20, 0.48-0) = 0.54 + 0.48 = 1.02 (prev C)
        # Month 3 DP:
        #   A: 0.50 + max(1.12-0, 1.20-0.20, 1.02-0.30) = 0.50 + 1.12 = 1.62 (prev A)
        #   B: 0.76 + max(1.12-0.20, 1.20-0, 1.02-0.20) = 0.76 + 1.20 = 1.96 (prev B)
        #   C: 0.78 + max(1.12-0.30, 1.20-0.20, 1.02-0) = 0.78 + 1.02 = 1.80 (prev C)
        # Optimal: (from C) -> B -> B -> B, score = 1.96, 1 migration, 100 km.
        schedule_df, summary = optimize_apiary_schedule(
            suitability_df=suitability_df,
            flowering_df=flowering_df,
            travel_matrix_df=travel_matrix_df,
            alpha=0.6,
            beta=0.4,
            lambda_distance=0.20,
            lambda_migration=0.10,
            initial_location="C",
        )

        self.assertEqual(schedule_df["location_id"].tolist(), ["B", "B", "B"])
        self.assertEqual(schedule_df["previous_location"].tolist(), ["C", "B", "B"])
        self.assertAlmostEqual(schedule_df.loc[0, "travel_distance"], 100.0, places=9)
        self.assertAlmostEqual(schedule_df.loc[0, "transition_cost"], 0.20, places=9)
        self.assertAlmostEqual(schedule_df.loc[0, "cumulative_score"], 0.38, places=9)
        self.assertAlmostEqual(summary["total_objective_score"], 1.96, places=9)
        self.assertEqual(summary["num_migrations"], 1)

    def test_zero_distance_travel_matrix(self) -> None:
        """All-zero distance matrix avoids division by zero and still applies lambda_migration."""
        suitability_df = pd.DataFrame(
            {"location_id": ["A", "B"], "suitability_score": [0.5, 0.5]}
        )
        flowering_df = pd.DataFrame(
            {
                "location_id": ["A", "B", "A", "B"],
                "month": [1, 1, 2, 2],
                "forage_score": [0.9, 0.4, 0.4, 0.9],
            }
        )
        travel_matrix_df = pd.DataFrame(
            [[0.0, 0.0], [0.0, 0.0]], index=["A", "B"], columns=["A", "B"]
        )

        # Month 2 reward gain for moving A -> B is 0.6 * (0.9 - 0.4) = 0.30.
        # With lambda_migration = 0.15 and d_max = 0, transition cost is 0.15 (still worth moving).
        schedule_df, summary = optimize_apiary_schedule(
            suitability_df,
            flowering_df,
            travel_matrix_df,
            alpha=0.6,
            beta=0.4,
            lambda_distance=0.5,
            lambda_migration=0.15,
        )
        self.assertEqual(schedule_df["location_id"].tolist(), ["A", "B"])
        self.assertAlmostEqual(schedule_df.loc[1, "travel_distance"], 0.0, places=12)
        self.assertAlmostEqual(schedule_df.loc[1, "transition_cost"], 0.15, places=12)
        self.assertEqual(summary["num_migrations"], 1)

        # With lambda_migration = 0.40 > 0.30, staying at A is better even though distance is 0.
        schedule_stay, summary_stay = optimize_apiary_schedule(
            suitability_df,
            flowering_df,
            travel_matrix_df,
            alpha=0.6,
            beta=0.4,
            lambda_distance=0.5,
            lambda_migration=0.40,
        )
        self.assertEqual(schedule_stay["location_id"].tolist(), ["A", "A"])
        self.assertEqual(summary_stay["num_migrations"], 0)

    def test_deterministic_tie_breaking(self) -> None:
        """Verify tie-breaking prefers staying first, then lexicographically smaller ID."""
        # Case 1: Identical locations & zero penalties -> final month tie picks 'A', stays at 'A'
        suitability_df = pd.DataFrame(
            {"location_id": ["C", "A", "B"], "suitability_score": [0.7, 0.7, 0.7]}
        )
        flowering_df = pd.DataFrame(
            {
                "location_id": ["C", "A", "B", "C", "A", "B"],
                "month": [1, 1, 1, 2, 2, 2],
                "forage_score": [0.8, 0.8, 0.8, 0.8, 0.8, 0.8],
            }
        )
        travel_matrix_df = pd.DataFrame(
            [[0.0, 10.0, 10.0], [10.0, 0.0, 10.0], [10.0, 10.0, 0.0]],
            index=["C", "A", "B"],
            columns=["C", "A", "B"],
        )

        schedule_df, summary = optimize_apiary_schedule(
            suitability_df,
            flowering_df,
            travel_matrix_df,
            lambda_distance=0.0,
            lambda_migration=0.0,
        )
        # Even with zero transition cost, tie-breaking prefers staying and lexicographically smallest ID
        self.assertEqual(schedule_df["location_id"].tolist(), ["A", "A"])
        self.assertEqual(summary["num_migrations"], 0)

        # Case 2: Tie between moving from 'A' vs moving from 'B' into 'C' in Month 2 -> picks 'A'
        suit_2 = pd.DataFrame(
            {"location_id": ["C", "B", "A"], "suitability_score": [0.5, 0.5, 0.5]}
        )
        flow_2 = pd.DataFrame(
            {
                "location_id": ["A", "B", "C", "A", "B", "C"],
                "month": [1, 1, 1, 2, 2, 2],
                "forage_score": [0.9, 0.9, 0.1, 0.0, 0.0, 1.0],
            }
        )
        travel_2 = pd.DataFrame(
            [[0.0, 50.0, 50.0], [50.0, 0.0, 50.0], [50.0, 50.0, 0.0]],
            index=["C", "B", "A"],
            columns=["C", "B", "A"],
        )
        sched_2, _ = optimize_apiary_schedule(
            suit_2, flow_2, travel_2, lambda_distance=0.1, lambda_migration=0.05
        )
        self.assertEqual(sched_2["location_id"].tolist(), ["A", "C"])

        # Case 3: Tie between staying at 'B' vs moving from 'A' into 'B' -> prefers staying at 'B'
        suit_3 = pd.DataFrame({"location_id": ["A", "B"], "suitability_score": [0.5, 0.5]})
        flow_3 = pd.DataFrame(
            {
                "location_id": ["A", "B", "A", "B"],
                "month": [1, 1, 2, 2],
                # At month 1, R(1,A) - R(1,B) = 0.6*(1.0 - 0.5) = 0.30 == C(A, B) = 0.30
                "forage_score": [1.0, 0.5, 0.0, 1.0],
            }
        )
        travel_3 = pd.DataFrame(
            [[0.0, 100.0], [100.0, 0.0]], index=["A", "B"], columns=["A", "B"]
        )
        sched_3, summary_3 = optimize_apiary_schedule(
            suit_3, flow_3, travel_3, alpha=0.6, beta=0.4, lambda_distance=0.2, lambda_migration=0.1
        )
        self.assertEqual(sched_3["location_id"].tolist(), ["B", "B"])
        self.assertEqual(summary_3["num_migrations"], 0)

    def test_missing_forage_values_raises(self) -> None:
        """Missing NaN forage scores or dropped month rows must raise ValueError."""
        suitability_df, flowering_df, travel_matrix_df = build_hand_verifiable_inputs()

        # NaN forage value
        flowering_nan = flowering_df.copy()
        flowering_nan.loc[0, "forage_score"] = np.nan
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(suitability_df, flowering_nan, travel_matrix_df)

        # Missing (location_id, month) pair
        flowering_dropped = flowering_df.iloc[1:].copy()
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(suitability_df, flowering_dropped, travel_matrix_df)

    def test_invalid_scores_and_weights_raise(self) -> None:
        """Scores outside [0, 1] or invalid weights must raise ValueError."""
        suitability_df, flowering_df, travel_matrix_df = build_hand_verifiable_inputs()

        # Suitability > 1
        bad_suit = suitability_df.copy()
        bad_suit.loc[0, "suitability_score"] = 1.2
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(bad_suit, flowering_df, travel_matrix_df)

        # Forage < 0
        bad_forage = flowering_df.copy()
        bad_forage.loc[0, "forage_score"] = -0.1
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(suitability_df, bad_forage, travel_matrix_df)

        # alpha + beta != 1
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(
                suitability_df, flowering_df, travel_matrix_df, alpha=0.7, beta=0.5
            )

        # Negative transition penalty
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(
                suitability_df, flowering_df, travel_matrix_df, lambda_distance=-0.1
            )

    def test_mismatched_location_ids_raises(self) -> None:
        """Mismatched IDs across inputs or unknown initial_location must raise ValueError."""
        suitability_df, flowering_df, travel_matrix_df = build_hand_verifiable_inputs()

        # Mismatched flowering_df location_id
        bad_flow = flowering_df.copy()
        bad_flow["location_id"] = bad_flow["location_id"].replace({"C": "Z"})
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(suitability_df, bad_flow, travel_matrix_df)

        # Mismatched travel_matrix_df column/index
        bad_travel = travel_matrix_df.rename(index={"C": "Z"}, columns={"C": "Z"})
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(suitability_df, flowering_df, bad_travel)

        # Unknown initial_location
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(
                suitability_df, flowering_df, travel_matrix_df, initial_location="UNKNOWN"
            )

    def test_negative_and_invalid_travel_matrix_raises(self) -> None:
        """Negative distances or non-zero diagonal must raise ValueError."""
        suitability_df, flowering_df, travel_matrix_df = build_hand_verifiable_inputs()

        # Negative distance
        neg_travel = travel_matrix_df.copy()
        neg_travel.loc["A", "B"] = -10.0
        neg_travel.loc["B", "A"] = -10.0
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(suitability_df, flowering_df, neg_travel)

        # Non-zero diagonal
        bad_diag = travel_matrix_df.copy()
        bad_diag.loc["A", "A"] = 5.0
        with self.assertRaises(ValueError):
            optimize_apiary_schedule(suitability_df, flowering_df, bad_diag)

    def test_asymmetric_travel_matrix_accepted(self) -> None:
        """Asymmetric road-distance matrices (d(A, B) != d(B, A)) are valid and directional."""
        suitability_df = pd.DataFrame(
            {"location_id": ["A", "B"], "suitability_score": [0.5, 0.5]}
        )
        flowering_df = pd.DataFrame(
            {
                "location_id": ["A", "B", "A", "B", "A", "B"],
                "month": [1, 1, 2, 2, 3, 3],
                "forage_score": [1.0, 0.0, 0.0, 1.0, 1.0, 0.0],
            }
        )
        # Asymmetric distances: A -> B is short (20 km), B -> A is long (200 km).
        # D_max = 200 km -> norm(A->B) = 0.1, norm(B->A) = 1.0.
        # With alpha=0.6, beta=0.4, lambda_distance=0.5, lambda_migration=0.15:
        #   C(A, B) = 0.5 * 0.1 + 0.15 = 0.20, C(B, A) = 0.5 * 1.0 + 0.15 = 0.65.
        #   Month 1: A = 0.80, B = 0.20
        #   Month 2: A = 0.20, B = 0.80
        #   Month 3: A = 0.80, B = 0.50
        #   Schedules: A->A->A = 1.80, A->B->A = 1.55, A->B->B = 1.90 (optimal).
        flowering_df.loc[
            (flowering_df["month"] == 3) & (flowering_df["location_id"] == "B"), "forage_score"
        ] = 0.5
        asymmetric_travel = pd.DataFrame(
            [[0.0, 20.0], [200.0, 0.0]],
            index=["A", "B"],
            columns=["A", "B"],
        )

        schedule_df, summary = optimize_apiary_schedule(
            suitability_df=suitability_df,
            flowering_df=flowering_df,
            travel_matrix_df=asymmetric_travel,
            alpha=0.6,
            beta=0.4,
            lambda_distance=0.5,
            lambda_migration=0.15,
        )

        self.assertEqual(schedule_df["location_id"].tolist(), ["A", "B", "B"])
        self.assertAlmostEqual(schedule_df.loc[1, "travel_distance"], 20.0, places=9)
        self.assertAlmostEqual(schedule_df.loc[1, "transition_cost"], 0.20, places=9)
        self.assertAlmostEqual(summary["total_objective_score"], 1.90, places=9)
        self.assertEqual(summary["num_migrations"], 1)

    def test_travel_matrix_with_location_id_column(self) -> None:
        """Accepts travel_matrix_df loaded with or without index_col=0."""
        suitability_df, flowering_df, travel_matrix_df = build_hand_verifiable_inputs()
        travel_as_col = travel_matrix_df.reset_index().rename(columns={"index": "location_id"})

        sched_a, sum_a = optimize_apiary_schedule(suitability_df, flowering_df, travel_matrix_df)
        sched_b, sum_b = optimize_apiary_schedule(suitability_df, flowering_df, travel_as_col)

        pd.testing.assert_frame_equal(sched_a, sched_b)
        self.assertEqual(sum_a, sum_b)


if __name__ == "__main__":
    unittest.main(verbosity=2)
