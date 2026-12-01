
import unittest
import pandas as pd

from suitability import calculate_suitability


class TestSuitability(unittest.TestCase):

    def setUp(self):
        self.locations = pd.DataFrame({
            "location_id": ["L1", "L2"],
            "climate_score": [0.8, 0.6],
            "landcover_score": [0.9, 0.7],
            "accessibility_score": [0.7, 0.9],
        })

    def test_equal_weights_calculation(self):
        result = calculate_suitability(self.locations)

        self.assertAlmostEqual(
            result.loc[0, "suitability_score"], 0.8
        )
        self.assertAlmostEqual(
            result.loc[1, "suitability_score"], 0.7333333333
        )

    def test_custom_weights_calculation(self):
        weights = {
            "climate": 0.5,
            "landcover": 0.3,
            "accessibility": 0.2,
        }

        result = calculate_suitability(
            self.locations, weights
        )

        self.assertAlmostEqual(
            result.loc[0, "suitability_score"], 0.81
        )

    def test_scores_within_valid_range(self):
        result = calculate_suitability(self.locations)

        self.assertTrue(
            result["suitability_score"].between(0, 1).all()
        )

    def test_missing_columns_rejected(self):
        invalid = self.locations.drop(columns=["climate_score"])

        with self.assertRaises(ValueError):
            calculate_suitability(invalid)

    def test_duplicate_ids_rejected(self):
        invalid = self.locations.copy()
        invalid.loc[1, "location_id"] = "L1"

        with self.assertRaises(ValueError):
            calculate_suitability(invalid)

    def test_missing_values_rejected(self):
        invalid = self.locations.copy()
        invalid.loc[0, "climate_score"] = float("nan")

        with self.assertRaises(ValueError):
            calculate_suitability(invalid)

    def test_non_numeric_values_rejected(self):
        invalid = self.locations.copy()
        invalid["climate_score"] = ["high", 0.6]

        with self.assertRaises(ValueError):
            calculate_suitability(invalid)

    def test_infinite_values_rejected(self):
        invalid = self.locations.copy()
        invalid.loc[0, "climate_score"] = float("inf")

        with self.assertRaises(ValueError):
            calculate_suitability(invalid)

    def test_out_of_range_scores_rejected(self):
        invalid = self.locations.copy()
        invalid.loc[0, "climate_score"] = 1.5

        with self.assertRaises(ValueError):
            calculate_suitability(invalid)

    def test_negative_weights_rejected(self):
        weights = {
            "climate": -0.2,
            "landcover": 0.7,
            "accessibility": 0.5,
        }

        with self.assertRaises(ValueError):
            calculate_suitability(self.locations, weights)

    def test_weights_not_summing_to_one_rejected(self):
        weights = {
            "climate": 0.4,
            "landcover": 0.4,
            "accessibility": 0.4,
        }

        with self.assertRaises(ValueError):
            calculate_suitability(self.locations, weights)

    def test_original_order_preserved(self):
        result = calculate_suitability(self.locations)

        self.assertEqual(
            result["location_id"].tolist(),
            ["L1", "L2"]
        )

    def test_empty_dataframe_rejected(self):
        empty = self.locations.iloc[0:0]

        with self.assertRaises(ValueError):
            calculate_suitability(empty)


if __name__ == "__main__":
    unittest.main()
