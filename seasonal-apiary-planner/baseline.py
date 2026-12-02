"""Greedy baseline algorithm for the Seasonal Apiary Planner.

Selects one apiary location per month by maximizing the immediate net score:
    net_score = monthly_reward - transition_cost
without looking ahead to future months. Uses the same reward weights,
transition-cost formula, and output structure as ``optimizer.py`` so both
algorithms can be compared fairly.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

TIE_TOLERANCE = 1e-12
WEIGHT_SUM_TOLERANCE = 1e-9
MATRIX_TOLERANCE = 1e-9

SCHEDULE_COLUMNS = [
    "month",
    "location_id",
    "forage_score",
    "suitability_score",
    "monthly_reward",
    "previous_location",
    "travel_distance",
    "transition_cost",
    "cumulative_score",
]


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


def _validate_weights(
    alpha: float,
    beta: float,
    lambda_distance: float,
    lambda_migration: float,
) -> tuple[float, float, float, float]:
    """Validate reward weights (alpha, beta) and transition penalty weights."""
    for name, val in [
        ("alpha", alpha),
        ("beta", beta),
        ("lambda_distance", lambda_distance),
        ("lambda_migration", lambda_migration),
    ]:
        if not _is_valid_number(val):
            raise ValueError(f"Parameter '{name}' must be a finite number, got {val!r}.")

    alpha_f = float(alpha)
    beta_f = float(beta)
    lam_dist_f = float(lambda_distance)
    lam_mig_f = float(lambda_migration)

    if alpha_f < 0.0 or beta_f < 0.0:
        raise ValueError(f"Weights 'alpha' ({alpha_f}) and 'beta' ({beta_f}) must be non-negative.")
    if abs((alpha_f + beta_f) - 1.0) > WEIGHT_SUM_TOLERANCE:
        raise ValueError(f"Weights must satisfy alpha + beta = 1.0, got {alpha_f + beta_f}.")
    if lam_dist_f < 0.0 or lam_mig_f < 0.0:
        raise ValueError(
            f"Penalty weights must be non-negative, got "
            f"lambda_distance={lam_dist_f}, lambda_migration={lam_mig_f}."
        )

    return alpha_f, beta_f, lam_dist_f, lam_mig_f


def _validate_location_ids(series: pd.Series, source_name: str) -> list[str]:
    """Validate that location IDs are non-null, non-empty strings."""
    if series.isna().any():
        raise ValueError(f"Missing location_id values found in {source_name}.")

    ids: list[str] = []
    for raw_id in series.tolist():
        if not isinstance(raw_id, str) or raw_id.strip() == "":
            raise ValueError(
                f"Invalid location_id {raw_id!r} in {source_name}; expected non-empty string."
            )
        ids.append(raw_id)
    return ids


def _validate_suitability(suitability_df: pd.DataFrame) -> dict[str, float]:
    """Validate suitability_df and return {location_id: suitability_score}."""
    if not isinstance(suitability_df, pd.DataFrame):
        raise ValueError("suitability_df must be a pandas DataFrame.")

    required = {"location_id", "suitability_score"}
    missing = required - set(suitability_df.columns)
    if missing:
        raise ValueError(f"suitability_df is missing required columns: {sorted(missing)}.")
    if suitability_df.empty:
        raise ValueError("suitability_df must contain at least one location.")

    loc_ids = _validate_location_ids(suitability_df["location_id"], "suitability_df")
    if len(set(loc_ids)) != len(loc_ids):
        raise ValueError("Duplicate location_id values found in suitability_df.")
    if suitability_df["suitability_score"].isna().any():
        raise ValueError("Missing suitability_score values found in suitability_df.")

    suitability_map: dict[str, float] = {}
    for loc_id, raw_score in zip(loc_ids, suitability_df["suitability_score"].tolist()):
        if not _is_valid_number(raw_score):
            raise ValueError(f"Invalid suitability_score {raw_score!r} for '{loc_id}'.")
        score = float(raw_score)
        if score < 0.0 or score > 1.0:
            raise ValueError(f"Suitability score for '{loc_id}' must be in [0, 1], got {score}.")
        suitability_map[loc_id] = score

    return suitability_map


def _validate_flowering(
    flowering_df: pd.DataFrame,
    expected_locations: set[str],
) -> tuple[list[int], dict[tuple[int, str], float]]:
    """Validate flowering_df and return (sorted_months, {(month, loc): forage_score})."""
    if not isinstance(flowering_df, pd.DataFrame):
        raise ValueError("flowering_df must be a pandas DataFrame.")

    required = {"location_id", "month", "forage_score"}
    missing = required - set(flowering_df.columns)
    if missing:
        raise ValueError(f"flowering_df is missing required columns: {sorted(missing)}.")
    if flowering_df.empty:
        raise ValueError("flowering_df must not be empty.")
    if flowering_df["forage_score"].isna().any():
        raise ValueError("Missing forage_score values found in flowering_df.")
    if flowering_df["month"].isna().any():
        raise ValueError("Missing month values found in flowering_df.")

    loc_ids = _validate_location_ids(flowering_df["location_id"], "flowering_df")
    if set(loc_ids) != expected_locations:
        extra = sorted(set(loc_ids) - expected_locations)
        missing_locs = sorted(expected_locations - set(loc_ids))
        raise ValueError(
            f"Location ID mismatch with flowering_df. Extra: {extra}; Missing: {missing_locs}."
        )

    forage_map: dict[tuple[int, str], float] = {}
    months_seen: set[int] = set()

    for loc_id, raw_month, raw_forage in zip(
        loc_ids, flowering_df["month"].tolist(), flowering_df["forage_score"].tolist()
    ):
        if not _is_valid_number(raw_month) or float(raw_month) != int(raw_month):
            raise ValueError(f"Invalid month {raw_month!r} for location '{loc_id}'.")
        month = int(raw_month)
        if month < 1 or month > 12:
            raise ValueError(f"Month must be between 1 and 12, got {month}.")

        if not _is_valid_number(raw_forage):
            raise ValueError(f"Invalid forage_score {raw_forage!r} for '{loc_id}', month {month}.")
        forage = float(raw_forage)
        if forage < 0.0 or forage > 1.0:
            raise ValueError(
                f"Forage score for '{loc_id}', month {month} must be in [0, 1], got {forage}."
            )

        key = (month, loc_id)
        if key in forage_map:
            raise ValueError(f"Duplicate entry for location '{loc_id}', month {month}.")
        forage_map[key] = forage
        months_seen.add(month)

    max_month = max(months_seen)
    expected_months = list(range(1, max_month + 1))
    if sorted(months_seen) != expected_months:
        missing_months = sorted(set(expected_months) - months_seen)
        raise ValueError(f"Months must form 1..{max_month}; missing: {missing_months}.")

    missing_pairs = [
        (loc_id, m)
        for loc_id in sorted(expected_locations)
        for m in expected_months
        if (m, loc_id) not in forage_map
    ]
    if missing_pairs:
        raise ValueError(f"Incomplete forage coverage for (location_id, month): {missing_pairs}.")

    return expected_months, forage_map


def _validate_travel_matrix(
    travel_matrix_df: pd.DataFrame,
    sorted_locations: list[str],
) -> pd.DataFrame:
    """Validate travel_matrix_df and align rows/columns (asymmetry is allowed)."""
    if not isinstance(travel_matrix_df, pd.DataFrame):
        raise ValueError("travel_matrix_df must be a pandas DataFrame.")
    if travel_matrix_df.empty:
        raise ValueError("travel_matrix_df must not be empty.")

    matrix = travel_matrix_df.copy()
    if "location_id" in matrix.columns:
        row_ids = _validate_location_ids(matrix["location_id"], "travel_matrix_df['location_id']")
        if len(set(row_ids)) != len(row_ids):
            raise ValueError("Duplicate row location_id values found in travel_matrix_df.")
        matrix = matrix.set_index("location_id")

    row_ids = _validate_location_ids(pd.Series(matrix.index.tolist()), "travel_matrix_df index")
    col_ids = _validate_location_ids(pd.Series(matrix.columns.tolist()), "travel_matrix_df columns")

    if len(set(row_ids)) != len(row_ids) or len(set(col_ids)) != len(col_ids):
        raise ValueError("Duplicate row or column labels found in travel_matrix_df.")

    expected_set = set(sorted_locations)
    if set(row_ids) != expected_set or set(col_ids) != expected_set:
        raise ValueError("travel_matrix_df labels do not match candidate location IDs.")

    matrix = matrix.loc[sorted_locations, sorted_locations]
    if matrix.isna().any().any():
        raise ValueError("Missing distance values found in travel_matrix_df.")

    values = np.zeros((len(sorted_locations), len(sorted_locations)), dtype=float)
    for r_idx, from_loc in enumerate(sorted_locations):
        for c_idx, to_loc in enumerate(sorted_locations):
            raw_dist = matrix.iloc[r_idx, c_idx]
            if not _is_valid_number(raw_dist):
                raise ValueError(
                    f"Non-numeric distance {raw_dist!r} from '{from_loc}' to '{to_loc}'."
                )
            dist = float(raw_dist)
            if dist < 0.0:
                raise ValueError(
                    f"Distance from '{from_loc}' to '{to_loc}' must be >= 0, got {dist}."
                )
            values[r_idx, c_idx] = dist

    aligned = pd.DataFrame(values, index=sorted_locations, columns=sorted_locations)
    for loc in sorted_locations:
        if abs(aligned.loc[loc, loc]) > MATRIX_TOLERANCE:
            raise ValueError(f"Travel matrix diagonal for '{loc}' must be 0.")

    # Directional road distances may be asymmetric, so d(i, j) != d(j, i) is permitted.
    return aligned


def _validate_movement_limits(
    max_travel_distance: float | None,
    min_stay_months: int | None,
    max_migrations: int | None,
) -> None:
    """Validate optional movement restriction parameters when provided."""
    if max_travel_distance is not None:
        if not _is_valid_number(max_travel_distance) or float(max_travel_distance) < 0.0:
            raise ValueError("max_travel_distance must be a non-negative finite number.")
    if min_stay_months is not None:
        if (
            not _is_valid_number(min_stay_months)
            or float(min_stay_months) != int(min_stay_months)
            or int(min_stay_months) < 1
        ):
            raise ValueError("min_stay_months must be an integer >= 1.")
    if max_migrations is not None:
        if (
            not _is_valid_number(max_migrations)
            or float(max_migrations) != int(max_migrations)
            or int(max_migrations) < 0
        ):
            raise ValueError("max_migrations must be an integer >= 0.")


# ---------------------------------------------------------------------------
# Core Scoring & Baseline Helpers
# ---------------------------------------------------------------------------


def calculate_location_score(
    forage_score: float,
    suitability_score: float,
    alpha: float = 0.6,
    beta: float = 0.4,
) -> float:
    """Compute monthly location reward R(m, l) = alpha * forage + beta * suitability."""
    return alpha * forage_score + beta * suitability_score


def calculate_travel_cost(
    from_location: str | None,
    to_location: str,
    distance_km: float,
    max_distance: float,
    lambda_distance: float = 0.2,
    lambda_migration: float = 0.1,
) -> float:
    """Compute transition cost C(i, j) for moving from ``from_location`` to ``to_location``.

    Returns 0.0 when there is no previous location (Month 1 without initial_location)
    or when the colony stays at the same location.
    """
    if from_location is None or from_location == to_location:
        return 0.0

    normalized_distance = (distance_km / max_distance) if max_distance > 0.0 else 0.0
    return lambda_distance * normalized_distance + lambda_migration


def calculate_migrations(
    schedule_df: pd.DataFrame,
    initial_location: str | None = None,
) -> int:
    """Count total colony relocations in a schedule DataFrame."""
    if not isinstance(schedule_df, pd.DataFrame) or "location_id" not in schedule_df.columns:
        raise ValueError("schedule_df must be a DataFrame containing 'location_id'.")
    if schedule_df.empty:
        return 0

    locations = schedule_df["location_id"].tolist()
    migrations = 0

    if "previous_location" in schedule_df.columns and initial_location is None:
        for prev_loc, curr_loc in zip(schedule_df["previous_location"].tolist(), locations):
            if prev_loc is not None and pd.notna(prev_loc) and prev_loc != curr_loc:
                migrations += 1
        return migrations

    prev_loc = initial_location
    for curr_loc in locations:
        if prev_loc is not None and prev_loc != curr_loc:
            migrations += 1
        prev_loc = curr_loc
    return migrations


def _is_move_allowed(
    prev_location: str | None,
    candidate_location: str,
    distance_km: float,
    consecutive_stay: int,
    migrations_so_far: int,
    max_travel_distance: float | None,
    min_stay_months: int | None,
    max_migrations: int | None,
) -> bool:
    """Check whether moving/staying satisfies any active movement restrictions."""
    if prev_location is None or prev_location == candidate_location:
        return True

    if max_travel_distance is not None and distance_km > max_travel_distance:
        return False
    if min_stay_months is not None and consecutive_stay < min_stay_months:
        return False
    if max_migrations is not None and migrations_so_far >= max_migrations:
        return False

    return True


def _is_better_candidate(
    candidate_net: float,
    candidate_loc: str,
    best_net: float,
    best_loc: str | None,
    prev_location: str | None,
) -> bool:
    """Compare candidate against current best with deterministic tie-breaking.

    On ties (within TIE_TOLERANCE), prefer staying at ``prev_location``,
    then lexicographically smaller ``location_id``.
    """
    if best_loc is None:
        return True
    if candidate_net > best_net + TIE_TOLERANCE:
        return True
    if abs(candidate_net - best_net) <= TIE_TOLERANCE:
        if prev_location is not None:
            if candidate_loc == prev_location and best_loc != prev_location:
                return True
            if best_loc == prev_location and candidate_loc != prev_location:
                return False
        return candidate_loc < best_loc
    return False


# ---------------------------------------------------------------------------
# Greedy Baseline Algorithm
# ---------------------------------------------------------------------------


def greedy_baseline(
    suitability_df: pd.DataFrame,
    flowering_df: pd.DataFrame,
    travel_matrix_df: pd.DataFrame,
    alpha: float = 0.6,
    beta: float = 0.4,
    lambda_distance: float = 0.2,
    lambda_migration: float = 0.1,
    initial_location: str | None = None,
    max_travel_distance: float | None = None,
    min_stay_months: int | None = None,
    max_migrations: int | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Generate a monthly apiary schedule using a myopic Greedy baseline.

    At each month, evaluates all feasible candidate locations and selects the
    one maximizing (monthly_reward - transition_cost) without lookahead.
    Movement restrictions are disabled by default (all set to None).
    """
    alpha_f, beta_f, lam_dist_f, lam_mig_f = _validate_weights(
        alpha, beta, lambda_distance, lambda_migration
    )
    suitability_map = _validate_suitability(suitability_df)
    sorted_locations = sorted(suitability_map.keys())
    months, forage_map = _validate_flowering(flowering_df, set(sorted_locations))
    aligned_travel_df = _validate_travel_matrix(travel_matrix_df, sorted_locations)
    _validate_movement_limits(max_travel_distance, min_stay_months, max_migrations)

    if initial_location is not None:
        if not isinstance(initial_location, str) or initial_location not in suitability_map:
            raise ValueError(
                f"initial_location {initial_location!r} is not in {sorted_locations}."
            )

    max_distance = float(aligned_travel_df.to_numpy().max())

    schedule_rows: list[dict[str, Any]] = []
    prev_loc = initial_location
    cumulative_score = 0.0
    migrations_so_far = 0
    # Treat initial_location as the pre-Month-1 position (0 completed stay months so far)
    consecutive_stay = 0

    for month in months:
        best_loc: str | None = None
        best_net = -float("inf")
        best_metrics: tuple[float, float, float, float, float] | None = None

        for cand_loc in sorted_locations:
            # Look up directional travel distance from prev_loc (row) to cand_loc (column)
            dist_km = 0.0 if prev_loc is None else float(aligned_travel_df.loc[prev_loc, cand_loc])

            if not _is_move_allowed(
                prev_location=prev_loc,
                candidate_location=cand_loc,
                distance_km=dist_km,
                consecutive_stay=consecutive_stay,
                migrations_so_far=migrations_so_far,
                max_travel_distance=max_travel_distance,
                min_stay_months=min_stay_months,
                max_migrations=max_migrations,
            ):
                continue

            forage_val = forage_map[(month, cand_loc)]
            suit_val = suitability_map[cand_loc]
            reward_val = calculate_location_score(forage_val, suit_val, alpha_f, beta_f)
            trans_cost = calculate_travel_cost(
                prev_loc, cand_loc, dist_km, max_distance, lam_dist_f, lam_mig_f
            )
            net_score = reward_val - trans_cost

            if _is_better_candidate(net_score, cand_loc, best_net, best_loc, prev_loc):
                best_net = net_score
                best_loc = cand_loc
                best_metrics = (forage_val, suit_val, reward_val, dist_km, trans_cost)

        if best_loc is None or best_metrics is None:
            raise ValueError(f"No feasible location satisfies movement constraints in month {month}.")

        forage_val, suit_val, reward_val, dist_km, trans_cost = best_metrics
        cumulative_score += reward_val - trans_cost

        if prev_loc is not None and prev_loc != best_loc:
            migrations_so_far += 1
            consecutive_stay = 1
        elif prev_loc == best_loc:
            consecutive_stay += 1
        else:
            consecutive_stay = 1

        schedule_rows.append(
            {
                "month": month,
                "location_id": best_loc,
                "forage_score": forage_val,
                "suitability_score": suit_val,
                "monthly_reward": reward_val,
                "previous_location": prev_loc,
                "travel_distance": dist_km,
                "transition_cost": trans_cost,
                "cumulative_score": cumulative_score,
            }
        )
        prev_loc = best_loc

    schedule_df = pd.DataFrame(schedule_rows, columns=SCHEDULE_COLUMNS)
    # Keep Python None (not NaN) for Month 1 when no initial_location is supplied
    schedule_df["previous_location"] = pd.Series(
        [row["previous_location"] for row in schedule_rows], dtype=object
    )

    total_reward = float(schedule_df["monthly_reward"].sum())
    total_transition_cost = float(schedule_df["transition_cost"].sum())
    summary_dict = {
        "total_objective_score": float(total_reward - total_transition_cost),
        "total_reward": total_reward,
        "total_transition_cost": total_transition_cost,
        "total_travel_distance": float(schedule_df["travel_distance"].sum()),
        "num_migrations": calculate_migrations(schedule_df, initial_location=initial_location),
    }

    return schedule_df, summary_dict


# ---------------------------------------------------------------------------
# Sample Dataset Runner
# ---------------------------------------------------------------------------


def run_sample_baseline(
    base_dir: Path | None = None,
    travel_filename: str = "travel_matrix.csv",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run the Greedy baseline on the simulated sample datasets in data/.

    Uses Mansi's ``suitability.calculate_suitability()`` to compute location
    suitability scores from ``data/locations.csv``.
    """
    from suitability import calculate_suitability

    project_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
    data_dir = project_dir / "data"

    locations_df = pd.read_csv(data_dir / "locations.csv")
    flowering_df = pd.read_csv(data_dir / "flowering_calendar.csv")
    travel_matrix_df = pd.read_csv(data_dir / travel_filename, index_col=0)

    suitability_df = calculate_suitability(locations_df)

    return greedy_baseline(
        suitability_df=suitability_df,
        flowering_df=flowering_df,
        travel_matrix_df=travel_matrix_df,
    )


if __name__ == "__main__":
    print("=== Seasonal Apiary Planner — Greedy Baseline (Simulated Sample Data) ===")
    print("NOTE: Uses illustrative/simulated CSV data in data/; not a field-tested plan.\n")

    sample_schedule, sample_summary = run_sample_baseline()
    print(sample_schedule.to_string(index=False))
    print("\nSummary:")
    for key, value in sample_summary.items():
        if isinstance(value, float):
            print(f"  {key}: {value:.6f}")
        else:
            print(f"  {key}: {value}")
