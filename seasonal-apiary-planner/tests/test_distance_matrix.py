"""Unit tests for distance_matrix.py (Haversine and mocked OSRM Table API)."""

from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd

# Ensure project root is importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from distance_matrix import (
    EARTH_RADIUS_KM,
    build_travel_matrix,
    calculate_haversine_matrix,
    calculate_road_matrix,
    haversine_distance,
    save_travel_matrix,
)


def _mock_http_response(payload: dict, status: int = 200) -> MagicMock:
    """Create a mock urllib response context manager returning JSON payload."""
    body = json.dumps(payload).encode("utf-8")
    mock_resp = MagicMock()
    mock_resp.status = status
    mock_resp.read.return_value = body
    mock_resp.__enter__.return_value = mock_resp
    mock_resp.__exit__.return_value = False
    return mock_resp


def _sample_locations_unordered() -> pd.DataFrame:
    """Return 3 test locations in non-alphabetical ID order."""
    return pd.DataFrame(
        {
            "location_id": ["LOC_C", "LOC_A", "LOC_B"],
            "latitude": [13.9300, 12.4200, 13.3200],
            "longitude": [75.5700, 75.7400, 75.7700],
        }
    )


class TestDistanceMatrix(unittest.TestCase):
    """Tests for Haversine distances, OSRM road distances, and common interface."""

    def test_identical_coordinates_produce_zero_distance(self) -> None:
        """Identical coordinates must produce exactly 0.0 km."""
        self.assertEqual(haversine_distance(12.42, 75.74, 12.42, 75.74), 0.0)
        self.assertEqual(haversine_distance(0.0, 0.0, 0.0, 0.0), 0.0)

    def test_haversine_distance_positive_for_different_coordinates(self) -> None:
        """Different coordinates produce positive distance matching spherical geometry."""
        # 1 degree along a meridian = EARTH_RADIUS_KM * (pi / 180) ≈ 111.195 km
        dist = haversine_distance(12.0, 75.0, 13.0, 75.0)
        expected = EARTH_RADIUS_KM * math.radians(1.0)
        self.assertGreater(dist, 0.0)
        self.assertAlmostEqual(dist, expected, places=6)

    def test_haversine_matrix_has_zero_diagonal(self) -> None:
        """Haversine matrix diagonal entries must all be 0.0."""
        locations_df = _sample_locations_unordered()
        matrix = calculate_haversine_matrix(locations_df)

        for loc_id in locations_df["location_id"]:
            self.assertEqual(matrix.loc[loc_id, loc_id], 0.0)

    def test_haversine_matrix_is_symmetric(self) -> None:
        """Haversine matrix must be symmetric across all pairs."""
        locations_df = _sample_locations_unordered()
        matrix = calculate_haversine_matrix(locations_df)

        for loc_i in matrix.index:
            for loc_j in matrix.columns:
                self.assertAlmostEqual(matrix.loc[loc_i, loc_j], matrix.loc[loc_j, loc_i], places=12)

    def test_location_id_order_is_preserved(self) -> None:
        """Both Haversine and OSRM modes preserve original location_id row/column order."""
        locations_df = _sample_locations_unordered()
        expected_order = ["LOC_C", "LOC_A", "LOC_B"]

        haversine_matrix = calculate_haversine_matrix(locations_df)
        self.assertEqual(list(haversine_matrix.index), expected_order)
        self.assertEqual(list(haversine_matrix.columns), expected_order)

        payload = {
            "code": "Ok",
            "distances": [
                [0.0, 185000.0, 82000.0],
                [186000.0, 0.0, 112000.0],
                [81000.0, 115000.0, 0.0],
            ],
        }
        with patch("distance_matrix.urllib.request.urlopen", return_value=_mock_http_response(payload)):
            road_matrix = calculate_road_matrix(locations_df)

        self.assertEqual(list(road_matrix.index), expected_order)
        self.assertEqual(list(road_matrix.columns), expected_order)

    def test_invalid_latitude_or_longitude_rejected(self) -> None:
        """Out-of-range or non-numeric coordinates must raise ValueError."""
        with self.assertRaises(ValueError):
            haversine_distance(95.0, 75.0, 12.0, 75.0)
        with self.assertRaises(ValueError):
            haversine_distance(-91.0, 75.0, 12.0, 75.0)
        with self.assertRaises(ValueError):
            haversine_distance(12.0, 181.0, 12.0, 75.0)
        with self.assertRaises(ValueError):
            haversine_distance(12.0, 75.0, 12.0, -185.0)
        with self.assertRaises(ValueError):
            haversine_distance(float("nan"), 75.0, 12.0, 75.0)

        bad_df = pd.DataFrame(
            {"location_id": ["A"], "latitude": [100.0], "longitude": [75.0]}
        )
        with self.assertRaises(ValueError):
            calculate_haversine_matrix(bad_df)

    def test_unsupported_distance_mode_rejected(self) -> None:
        """Unsupported modes in build_travel_matrix must raise ValueError."""
        locations_df = _sample_locations_unordered()
        with self.assertRaises(ValueError):
            build_travel_matrix(locations_df, mode="manhattan")
        with self.assertRaises(ValueError):
            build_travel_matrix(locations_df, mode="air")

    def test_osrm_response_parsed_and_metres_converted_to_km(self) -> None:
        """OSRM request uses lon,lat order, annotations=distance, and converts metres to km."""
        locations_df = pd.DataFrame(
            {
                "location_id": ["S1", "S2"],
                "latitude": [12.42, 13.32],
                "longitude": [75.74, 75.77],
            }
        )
        payload = {
            "code": "Ok",
            "distances": [
                [0.0, 123450.0],
                [125600.0, 0.0],
            ],
        }

        with patch(
            "distance_matrix.urllib.request.urlopen", return_value=_mock_http_response(payload)
        ) as mock_urlopen:
            matrix = build_travel_matrix(locations_df, mode="road")

            # Verify longitude,latitude coordinate ordering and annotations=distance
            request_obj = mock_urlopen.call_args[0][0]
            self.assertIn("75.74,12.42;75.77,13.32", request_obj.full_url)
            self.assertIn("annotations=distance", request_obj.full_url)

        self.assertAlmostEqual(matrix.loc["S1", "S1"], 0.0, places=9)
        self.assertAlmostEqual(matrix.loc["S2", "S2"], 0.0, places=9)
        self.assertAlmostEqual(matrix.loc["S1", "S2"], 123.45, places=9)
        self.assertAlmostEqual(matrix.loc["S2", "S1"], 125.60, places=9)

    def test_osrm_null_distances_raise_clear_error(self) -> None:
        """Null route distances in OSRM response must raise ValueError (not zero)."""
        locations_df = pd.DataFrame(
            {
                "location_id": ["S1", "S2"],
                "latitude": [12.42, 13.32],
                "longitude": [75.74, 75.77],
            }
        )
        payload = {
            "code": "Ok",
            "distances": [
                [0.0, None],
                [125000.0, 0.0],
            ],
        }

        with patch("distance_matrix.urllib.request.urlopen", return_value=_mock_http_response(payload)):
            with self.assertRaises(ValueError) as ctx:
                calculate_road_matrix(locations_df)

        self.assertIn("null", str(ctx.exception).lower())
        self.assertIn("S1", str(ctx.exception))
        self.assertIn("S2", str(ctx.exception))

    def test_osrm_http_errors_and_timeouts_handled(self) -> None:
        """OSRM HTTP errors, timeouts, network errors, and non-Ok codes raise clear exceptions."""
        locations_df = pd.DataFrame(
            {
                "location_id": ["S1", "S2"],
                "latitude": [12.42, 13.32],
                "longitude": [75.74, 75.77],
            }
        )

        # HTTP 503 error
        http_err = urllib.error.HTTPError(
            url="https://router.project-osrm.org/table/v1/driving/...",
            code=503,
            msg="Service Unavailable",
            hdrs=None,
            fp=None,
        )
        with patch("distance_matrix.urllib.request.urlopen", side_effect=http_err):
            with self.assertRaises(RuntimeError) as ctx:
                calculate_road_matrix(locations_df)
            self.assertIn("503", str(ctx.exception))

        # Timeout error
        with patch("distance_matrix.urllib.request.urlopen", side_effect=TimeoutError("timed out")):
            with self.assertRaises(TimeoutError) as ctx:
                calculate_road_matrix(locations_df, timeout=5)
            self.assertIn("timed out", str(ctx.exception).lower())

        # Non-Ok OSRM API code
        bad_code_payload = {"code": "NoRoute", "message": "Impossible route between points"}
        with patch(
            "distance_matrix.urllib.request.urlopen",
            return_value=_mock_http_response(bad_code_payload),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                calculate_road_matrix(locations_df)
            self.assertIn("NoRoute", str(ctx.exception))

        # Wrong matrix dimensions
        bad_dims_payload = {"code": "Ok", "distances": [[0.0]]}
        with patch(
            "distance_matrix.urllib.request.urlopen",
            return_value=_mock_http_response(bad_dims_payload),
        ):
            with self.assertRaises(ValueError):
                calculate_road_matrix(locations_df)

    def test_asymmetric_osrm_matrices_preserved(self) -> None:
        """Asymmetric road distances from OSRM must be preserved without forcing symmetry."""
        locations_df = _sample_locations_unordered()
        payload = {
            "code": "Ok",
            "distances": [
                [0.0, 180000.0, 75000.0],
                [195000.0, 0.0, 110000.0],
                [80000.0, 122000.0, 0.0],
            ],
        }

        with patch("distance_matrix.urllib.request.urlopen", return_value=_mock_http_response(payload)):
            matrix = calculate_road_matrix(locations_df)

        self.assertAlmostEqual(matrix.loc["LOC_C", "LOC_A"], 180.0, places=9)
        self.assertAlmostEqual(matrix.loc["LOC_A", "LOC_C"], 195.0, places=9)
        self.assertNotEqual(matrix.loc["LOC_C", "LOC_A"], matrix.loc["LOC_A", "LOC_C"])
        self.assertAlmostEqual(matrix.loc["LOC_A", "LOC_B"], 110.0, places=9)
        self.assertAlmostEqual(matrix.loc["LOC_B", "LOC_A"], 122.0, places=9)

    def test_save_travel_matrix_preserves_labels(self) -> None:
        """Saving and reloading a generated travel matrix preserves location_id labels."""
        locations_df = _sample_locations_unordered()
        matrix = calculate_haversine_matrix(locations_df)

        with tempfile.TemporaryDirectory() as tmpdir:
            saved_path = save_travel_matrix(matrix, mode="haversine", base_dir=tmpdir)
            self.assertEqual(saved_path.name, "travel_matrix_haversine.csv")
            reloaded = pd.read_csv(saved_path, index_col=0)

        pd.testing.assert_frame_equal(matrix, reloaded)


if __name__ == "__main__":
    unittest.main(verbosity=2)
