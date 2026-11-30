"""Distance matrix generation for the Seasonal Apiary Planner.

Supports two distance calculation modes:
1. ``haversine``: Straight-line great-circle distance (km) computed from
   latitude and longitude using Earth's mean radius (6371.0 km).
2. ``road``: Road-network driving distance (km) fetched from the OSRM
   Table API backed by OpenStreetMap data. Road distances may be
   asymmetric due to one-way roads and directional routing.

Both modes return a pandas DataFrame indexed and columned by ``location_id``,
directly compatible with ``optimizer.optimize_apiary_schedule``.
"""

from __future__ import annotations

import argparse
import json
import math
import socket
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# Mean Earth radius in kilometres (widely adopted spherical approximation)
EARTH_RADIUS_KM = 6371.0

SUPPORTED_MODES = ("haversine", "road")

DEFAULT_OSRM_BASE_URL = "https://router.project-osrm.org"
DEFAULT_OSRM_PROFILE = "driving"
DEFAULT_OSRM_TIMEOUT = 30

DEFAULT_OUTPUT_FILENAMES = {
    "haversine": "travel_matrix_haversine.csv",
    "road": "travel_matrix_road.csv",
}


# ---------------------------------------------------------------------------
# Validation Helpers
# ---------------------------------------------------------------------------


def _is_valid_number(value: Any) -> bool:
    """Return True if value is a finite real number (excluding booleans)."""
    if isinstance(value, (bool, np.bool_)):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


def _validate_coordinate(value: Any, name: str, min_val: float, max_val: float) -> float:
    """Validate that a latitude or longitude is finite and within valid bounds."""
    if not _is_valid_number(value):
        raise ValueError(f"{name} must be a finite numeric value, got {value!r}.")
    coord = float(value)
    if coord < min_val or coord > max_val:
        raise ValueError(
            f"{name} must be between {min_val} and {max_val} degrees, got {coord}."
        )
    return coord


def _validate_locations_df(
    locations_df: pd.DataFrame,
) -> tuple[list[str], list[float], list[float]]:
    """Validate locations_df and return (location_ids, latitudes, longitudes) in original order."""
    if not isinstance(locations_df, pd.DataFrame):
        raise ValueError("locations_df must be a pandas DataFrame.")

    required_cols = {"location_id", "latitude", "longitude"}
    missing_cols = required_cols - set(locations_df.columns)
    if missing_cols:
        raise ValueError(f"locations_df is missing required columns: {sorted(missing_cols)}.")

    if locations_df.empty:
        raise ValueError("locations_df must contain at least one location.")

    if locations_df["location_id"].isna().any():
        raise ValueError("Missing location_id values found in locations_df.")
    if locations_df["latitude"].isna().any():
        raise ValueError("Missing latitude values found in locations_df.")
    if locations_df["longitude"].isna().any():
        raise ValueError("Missing longitude values found in locations_df.")

    location_ids: list[str] = []
    latitudes: list[float] = []
    longitudes: list[float] = []
    seen_ids: set[str] = set()

    for raw_id, raw_lat, raw_lon in zip(
        locations_df["location_id"].tolist(),
        locations_df["latitude"].tolist(),
        locations_df["longitude"].tolist(),
    ):
        if not isinstance(raw_id, str) or raw_id.strip() == "":
            raise ValueError(
                f"Invalid location_id {raw_id!r}; expected a non-empty string."
            )
        if raw_id in seen_ids:
            raise ValueError(f"Duplicate location_id '{raw_id}' found in locations_df.")
        seen_ids.add(raw_id)

        lat = _validate_coordinate(raw_lat, f"latitude for '{raw_id}'", -90.0, 90.0)
        lon = _validate_coordinate(raw_lon, f"longitude for '{raw_id}'", -180.0, 180.0)

        location_ids.append(raw_id)
        latitudes.append(lat)
        longitudes.append(lon)

    return location_ids, latitudes, longitudes


# ---------------------------------------------------------------------------
# A. Haversine Distance Calculation
# ---------------------------------------------------------------------------


def haversine_distance(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Compute straight-line great-circle distance in kilometres using the Haversine formula.

    Uses Earth's mean radius ``EARTH_RADIUS_KM = 6371.0`` km.
    Validates that latitudes lie in ``[-90, 90]`` and longitudes in ``[-180, 180]``.
    """
    lat1_f = _validate_coordinate(lat1, "lat1", -90.0, 90.0)
    lon1_f = _validate_coordinate(lon1, "lon1", -180.0, 180.0)
    lat2_f = _validate_coordinate(lat2, "lat2", -90.0, 90.0)
    lon2_f = _validate_coordinate(lon2, "lon2", -180.0, 180.0)

    if lat1_f == lat2_f and lon1_f == lon2_f:
        return 0.0

    phi1 = math.radians(lat1_f)
    phi2 = math.radians(lat2_f)
    delta_phi = math.radians(lat2_f - lat1_f)
    delta_lambda = math.radians(lon2_f - lon1_f)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(delta_lambda / 2.0) ** 2)
    )
    # Clamp against minor floating-point overshoot beyond [0, 1]
    a = min(1.0, max(0.0, a))
    central_angle = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

    return EARTH_RADIUS_KM * central_angle


# ---------------------------------------------------------------------------
# B. Haversine Matrix
# ---------------------------------------------------------------------------


def calculate_haversine_matrix(locations_df: pd.DataFrame) -> pd.DataFrame:
    """Calculate a symmetric square Haversine distance matrix (km) for all locations."""
    location_ids, latitudes, longitudes = _validate_locations_df(locations_df)
    n = len(location_ids)

    distances = np.zeros((n, n), dtype=float)
    for i in range(n):
        distances[i, i] = 0.0
        for j in range(i + 1, n):
            dist_km = haversine_distance(
                latitudes[i], longitudes[i], latitudes[j], longitudes[j]
            )
            distances[i, j] = dist_km
            distances[j, i] = dist_km

    matrix_df = pd.DataFrame(distances, index=location_ids, columns=location_ids)
    matrix_df.index.name = "location_id"
    return matrix_df


# ---------------------------------------------------------------------------
# C. OSRM Road-Distance Matrix
# ---------------------------------------------------------------------------


def calculate_road_matrix(
    locations_df: pd.DataFrame,
    base_url: str = DEFAULT_OSRM_BASE_URL,
    profile: str = DEFAULT_OSRM_PROFILE,
    timeout: float = DEFAULT_OSRM_TIMEOUT,
) -> pd.DataFrame:
    """Fetch a road-network distance matrix (km) using the OSRM Table API.

    Important details:
    - Coordinates are sent in ``longitude,latitude`` order as required by OSRM.
    - Distances are requested via ``annotations=distance``, returned in metres,
      and converted to kilometres.
    - Road-distance matrices may be asymmetric (e.g., due to one-way roads);
      asymmetry is intentionally preserved.
    - If OSRM fails or returns unreachable (null) routes, a descriptive
      exception is raised rather than silently substituting Haversine distances.
    """
    location_ids, latitudes, longitudes = _validate_locations_df(locations_df)

    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError("base_url must be a non-empty string.")
    if not isinstance(profile, str) or not profile.strip():
        raise ValueError("profile must be a non-empty string.")
    if not _is_valid_number(timeout) or float(timeout) <= 0.0:
        raise ValueError(f"timeout must be a positive number, got {timeout!r}.")

    n = len(location_ids)
    if n == 1:
        matrix_df = pd.DataFrame([[0.0]], index=location_ids, columns=location_ids)
        matrix_df.index.name = "location_id"
        return matrix_df

    # OSRM requires longitude,latitude coordinate ordering
    coord_pairs = [f"{lon},{lat}" for lat, lon in zip(latitudes, longitudes)]
    coords_segment = ";".join(coord_pairs)
    url = f"{base_url.rstrip('/')}/table/v1/{profile}/{coords_segment}?annotations=distance"

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "SeasonalApiaryPlanner/1.0"},
    )

    try:
        with urllib.request.urlopen(request, timeout=float(timeout)) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise RuntimeError(
                    f"OSRM Table API returned unexpected HTTP status {status}. "
                    "Road distances were not substituted with Haversine; "
                    "retry later or explicitly select mode='haversine'."
                )
            raw_body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"OSRM Table API HTTP error {exc.code} ({exc.reason}) while requesting {url}. "
            "Road distances were not substituted with Haversine; "
            "verify connectivity/server availability or explicitly select mode='haversine'."
        ) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise TimeoutError(
            f"OSRM Table API request timed out after {timeout} seconds ({url}). "
            "Road distances were not substituted with Haversine; "
            "retry with a higher timeout or explicitly select mode='haversine'."
        ) from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise TimeoutError(
                f"OSRM Table API request timed out after {timeout} seconds ({url}). "
                "Road distances were not substituted with Haversine; "
                "retry with a higher timeout or explicitly select mode='haversine'."
            ) from exc
        raise RuntimeError(
            f"Failed to reach OSRM Table API at {url}: {exc.reason}. "
            "Road distances were not substituted with Haversine; "
            "check your internet connection or explicitly select mode='haversine'."
        ) from exc

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"OSRM Table API returned invalid JSON: {exc}. "
            "Check the OSRM base_url or explicitly select mode='haversine'."
        ) from exc

    if not isinstance(payload, dict):
        raise ValueError("OSRM Table API response must be a JSON object.")

    code = payload.get("code")
    if code != "Ok":
        message = payload.get("message", "No details provided.")
        raise RuntimeError(
            f"OSRM Table API returned error code {code!r}: {message}. "
            "Road distances were not substituted with Haversine."
        )

    raw_distances = payload.get("distances")
    if not isinstance(raw_distances, list) or len(raw_distances) != n:
        actual_rows = len(raw_distances) if isinstance(raw_distances, list) else type(raw_distances).__name__
        raise ValueError(
            f"OSRM response 'distances' matrix has invalid row count: expected {n}, got {actual_rows}."
        )

    distances_km = np.zeros((n, n), dtype=float)
    for i, row in enumerate(raw_distances):
        if not isinstance(row, list) or len(row) != n:
            actual_cols = len(row) if isinstance(row, list) else type(row).__name__
            raise ValueError(
                f"OSRM response row {i} ('{location_ids[i]}') has invalid column count: "
                f"expected {n}, got {actual_cols}."
            )
        for j, raw_metres in enumerate(row):
            if raw_metres is None:
                raise ValueError(
                    f"OSRM could not find a road route from '{location_ids[i]}' to "
                    f"'{location_ids[j]}' (returned null distance). Null distances are not "
                    "replaced with zero; verify coordinates are near drivable roads or "
                    "explicitly select mode='haversine'."
                )
            if not _is_valid_number(raw_metres):
                raise ValueError(
                    f"OSRM returned non-numeric distance {raw_metres!r} from "
                    f"'{location_ids[i]}' to '{location_ids[j]}'."
                )
            dist_metres = float(raw_metres)
            if dist_metres < 0.0:
                raise ValueError(
                    f"OSRM returned negative distance {dist_metres} m from "
                    f"'{location_ids[i]}' to '{location_ids[j]}'."
                )
            dist_km = dist_metres / 1000.0
            if i == j:
                if abs(dist_km) > 1e-6:
                    raise ValueError(
                        f"OSRM returned non-zero diagonal distance {dist_km} km for "
                        f"'{location_ids[i]}'."
                    )
                dist_km = 0.0
            distances_km[i, j] = dist_km

    matrix_df = pd.DataFrame(distances_km, index=location_ids, columns=location_ids)
    matrix_df.index.name = "location_id"
    return matrix_df


# ---------------------------------------------------------------------------
# D. Common Interface
# ---------------------------------------------------------------------------


def build_travel_matrix(
    locations_df: pd.DataFrame,
    mode: str = "haversine",
    **kwargs: Any,
) -> pd.DataFrame:
    """Build a travel distance matrix (km) using either 'haversine' or 'road' mode."""
    if not isinstance(mode, str):
        raise ValueError(
            f"Unsupported distance mode {mode!r}. Supported modes: {SUPPORTED_MODES}."
        )

    normalized_mode = mode.strip().lower()
    if normalized_mode == "haversine":
        if kwargs:
            raise TypeError(
                f"Unexpected keyword arguments for haversine mode: {sorted(kwargs.keys())}."
            )
        return calculate_haversine_matrix(locations_df)

    if normalized_mode == "road":
        return calculate_road_matrix(locations_df, **kwargs)

    raise ValueError(
        f"Unsupported distance mode {mode!r}. Supported modes: {SUPPORTED_MODES}."
    )


# ---------------------------------------------------------------------------
# E. CSV Export and CLI Runner
# ---------------------------------------------------------------------------


def save_travel_matrix(
    travel_matrix_df: pd.DataFrame,
    output_path: str | Path | None = None,
    mode: str = "haversine",
    base_dir: str | Path | None = None,
) -> Path:
    """Save a generated travel matrix to CSV without overwriting data/travel_matrix.csv.

    Defaults to:
    - ``data/travel_matrix_haversine.csv`` for ``mode="haversine"``
    - ``data/travel_matrix_road.csv`` for ``mode="road"``
    """
    if not isinstance(travel_matrix_df, pd.DataFrame) or travel_matrix_df.empty:
        raise ValueError("travel_matrix_df must be a non-empty pandas DataFrame.")

    if output_path is not None:
        target_path = Path(output_path)
    else:
        normalized_mode = mode.strip().lower()
        if normalized_mode not in DEFAULT_OUTPUT_FILENAMES:
            raise ValueError(
                f"Unsupported distance mode {mode!r}. Supported modes: {SUPPORTED_MODES}."
            )
        project_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
        target_path = project_dir / "data" / DEFAULT_OUTPUT_FILENAMES[normalized_mode]

    df_to_save = travel_matrix_df.copy()
    df_to_save.index.name = "location_id"

    target_path.parent.mkdir(parents=True, exist_ok=True)
    df_to_save.to_csv(target_path, index=True)
    return target_path


def _parse_args() -> argparse.Namespace:
    """Parse command-line arguments for generating a distance matrix."""
    project_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Generate a travel distance matrix (km) for Seasonal Apiary Planner."
    )
    parser.add_argument(
        "--mode",
        choices=list(SUPPORTED_MODES),
        default="haversine",
        help="Distance calculation mode: 'haversine' (default) or 'road' (OSRM Table API).",
    )
    parser.add_argument(
        "--locations",
        type=Path,
        default=project_dir / "data" / "locations.csv",
        help="Path to candidate locations CSV (default: data/locations.csv).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=(
            "Optional output CSV path. Defaults to data/travel_matrix_haversine.csv "
            "or data/travel_matrix_road.csv."
        ),
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_OSRM_BASE_URL,
        help=f"OSRM server base URL for road mode (default: {DEFAULT_OSRM_BASE_URL}).",
    )
    parser.add_argument(
        "--profile",
        default=DEFAULT_OSRM_PROFILE,
        help=f"OSRM routing profile for road mode (default: {DEFAULT_OSRM_PROFILE}).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_OSRM_TIMEOUT,
        help=f"HTTP timeout in seconds for OSRM road mode (default: {DEFAULT_OSRM_TIMEOUT}).",
    )
    return parser.parse_args()


def main() -> None:
    """CLI entry point to generate and export a travel distance matrix."""
    args = _parse_args()
    locations_df = pd.read_csv(args.locations)

    kwargs: dict[str, Any] = {}
    if args.mode == "road":
        kwargs = {
            "base_url": args.base_url,
            "profile": args.profile,
            "timeout": args.timeout,
        }

    print(f"=== Seasonal Apiary Planner — Distance Matrix Generator (mode: {args.mode}) ===")
    if args.mode == "haversine":
        print(
            f"Method: Straight-line Haversine distance (Earth radius = {EARTH_RADIUS_KM} km).\n"
            "NOTE: Sample coordinates in data/locations.csv are simulated test data, "
            "not verified apiary sites.\n"
        )
    else:
        print(
            f"Method: OSRM Table API road-network estimate "
            f"(server: {args.base_url}, profile: {args.profile}).\n"
            "NOTE: Road distances are OpenStreetMap/OSRM estimates for simulated test "
            "coordinates, not verified real-world travel distances or apiary sites.\n"
        )

    matrix_df = build_travel_matrix(locations_df, mode=args.mode, **kwargs)
    saved_path = save_travel_matrix(matrix_df, output_path=args.output, mode=args.mode)

    print("Distance Matrix (km):")
    print(matrix_df.round(3).to_string())
    print(f"\nDistance method: {args.mode}")
    print(f"Saved travel matrix to: {saved_path}")


if __name__ == "__main__":
    main()
