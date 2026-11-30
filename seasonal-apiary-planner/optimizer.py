"""Dynamic Programming migration optimizer for the Seasonal Apiary Planner.

Implements the mathematical model and DP recurrence documented in
``optimizer_design.md`` to find a globally optimal monthly location sequence
for a single managed honeybee colony (or single managed apiary group).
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
    """Return True if value is a real, finite number (excluding booleans)."""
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
    """Validate reward weights (alpha, beta) and transition penalties."""
    for name, val in [
        ("alpha", alpha),
        ("beta", beta),
        ("lambda_distance", lambda_distance),
        ("lambda_migration", lambda_migration),
    ]:
        if not _is_valid_number(val):
            raise ValueError(f"Parameter '{name}' must be a finite numeric value, got {val!r}.")

    alpha_f = float(alpha)
    beta_f = float(beta)
    lam_dist_f = float(lambda_distance)
    lam_mig_f = float(lambda_migration)

    if alpha_f < 0.0 or beta_f < 0.0:
        raise ValueError(
            f"Reward weights 'alpha' ({alpha_f}) and 'beta' ({beta_f}) must be non-negative."
        )
    if abs((alpha_f + beta_f) - 1.0) > WEIGHT_SUM_TOLERANCE:
        raise ValueError(
            f"Reward weights must sum to 1.0, got alpha + beta = {alpha_f + beta_f}."
        )
    if lam_dist_f < 0.0 or lam_mig_f < 0.0:
        raise ValueError(
            f"Transition penalty weights must be non-negative, got "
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


def _validate_suitability_df(suitability_df: pd.DataFrame) -> dict[str, float]:
    """Validate suitability_df and return a {location_id: suitability_score} dict."""
    if not isinstance(suitability_df, pd.DataFrame):
        raise ValueError("suitability_df must be a pandas DataFrame.")

    required_cols = {"location_id", "suitability_score"}
    missing_cols = required_cols - set(suitability_df.columns)
    if missing_cols:
        raise ValueError(f"suitability_df is missing required columns: {sorted(missing_cols)}.")

    if suitability_df.empty:
        raise ValueError("suitability_df must contain at least one candidate location.")

    loc_ids = _validate_location_ids(suitability_df["location_id"], "suitability_df")
    if len(set(loc_ids)) != len(loc_ids):
        raise ValueError("Duplicate location_id values found in suitability_df.")

    if suitability_df["suitability_score"].isna().any():
        raise ValueError("Missing suitability_score values found in suitability_df.")

    suitability_map: dict[str, float] = {}
    for loc_id, raw_score in zip(loc_ids, suitability_df["suitability_score"].tolist()):
        if not _is_valid_number(raw_score):
            raise ValueError(
                f"Non-numeric suitability_score {raw_score!r} for location '{loc_id}'."
            )
        score = float(raw_score)
        if score < 0.0 or score > 1.0:
            raise ValueError(
                f"Suitability score for location '{loc_id}' must be in [0, 1], got {score}."
            )
        suitability_map[loc_id] = score

    return suitability_map


def _validate_flowering_df(
    flowering_df: pd.DataFrame,
    expected_locations: set[str],
) -> tuple[list[int], dict[tuple[int, str], float]]:
    """Validate flowering_df and return (sorted_months, {(month, loc): forage_score})."""
    if not isinstance(flowering_df, pd.DataFrame):
        raise ValueError("flowering_df must be a pandas DataFrame.")

    required_cols = {"location_id", "month", "forage_score"}
    missing_cols = required_cols - set(flowering_df.columns)
    if missing_cols:
        raise ValueError(f"flowering_df is missing required columns: {sorted(missing_cols)}.")

    if flowering_df.empty:
        raise ValueError("flowering_df must not be empty.")

    if flowering_df["forage_score"].isna().any():
        raise ValueError(
            "Missing forage_score values found in flowering_df; "
            "missing forage values are not filled automatically."
        )
    if flowering_df["month"].isna().any():
        raise ValueError("Missing month values found in flowering_df.")

    loc_ids = _validate_location_ids(flowering_df["location_id"], "flowering_df")
    flowering_loc_set = set(loc_ids)
    if flowering_loc_set != expected_locations:
        extra = sorted(flowering_loc_set - expected_locations)
        missing = sorted(expected_locations - flowering_loc_set)
        raise ValueError(
            f"Location ID mismatch between suitability_df and flowering_df. "
            f"Extra in flowering_df: {extra}; Missing from flowering_df: {missing}."
        )

    forage_map: dict[tuple[int, str], float] = {}
    months_seen: set[int] = set()

    for loc_id, raw_month, raw_forage in zip(
        loc_ids,
        flowering_df["month"].tolist(),
        flowering_df["forage_score"].tolist(),
    ):
        # Validate month is a positive integer
        if not _is_valid_number(raw_month) or float(raw_month) != int(raw_month):
            raise ValueError(f"Invalid month value {raw_month!r} for location '{loc_id}'.")
        month = int(raw_month)
        if month < 1:
            raise ValueError(f"Month must be a positive integer >= 1, got {month}.")

        # Validate forage score in [0, 1]
        if not _is_valid_number(raw_forage):
            raise ValueError(
                f"Non-numeric forage_score {raw_forage!r} for location '{loc_id}', month {month}."
            )
        forage = float(raw_forage)
        if forage < 0.0 or forage > 1.0:
            raise ValueError(
                f"Forage score for location '{loc_id}', month {month} must be in [0, 1], "
                f"got {forage}."
            )

        key = (month, loc_id)
        if key in forage_map:
            raise ValueError(
                f"Duplicate entry in flowering_df for location '{loc_id}', month {month}."
            )
        forage_map[key] = forage
        months_seen.add(month)

    max_month = max(months_seen)
    expected_months = list(range(1, max_month + 1))
    if sorted(months_seen) != expected_months:
        missing_months = sorted(set(expected_months) - months_seen)
        raise ValueError(
            f"Months in flowering_df must form a complete sequence 1..{max_month}. "
            f"Missing months: {missing_months}."
        )

    missing_pairs = [
        (loc_id, m)
        for loc_id in sorted(expected_locations)
        for m in expected_months
        if (m, loc_id) not in forage_map
    ]
    if missing_pairs:
        raise ValueError(
            f"Incomplete monthly forage coverage; missing (location_id, month) pairs: "
            f"{missing_pairs}."
        )

    return expected_months, forage_map


def _validate_travel_matrix_df(
    travel_matrix_df: pd.DataFrame,
    sorted_locations: list[str],
) -> pd.DataFrame:
    """Validate travel_matrix_df and return an aligned float DataFrame."""
    if not isinstance(travel_matrix_df, pd.DataFrame):
        raise ValueError("travel_matrix_df must be a pandas DataFrame.")
    if travel_matrix_df.empty:
        raise ValueError("travel_matrix_df must not be empty.")

    matrix = travel_matrix_df.copy()

    # Support matrices loaded without index_col=0 (where 'location_id' is a column)
    if "location_id" in matrix.columns:
        row_ids = _validate_location_ids(matrix["location_id"], "travel_matrix_df['location_id']")
        if len(set(row_ids)) != len(row_ids):
            raise ValueError("Duplicate row location_id values found in travel_matrix_df.")
        matrix = matrix.set_index("location_id")

    row_index_ids = _validate_location_ids(
        pd.Series(matrix.index.tolist()), "travel_matrix_df index"
    )
    col_ids = _validate_location_ids(
        pd.Series(matrix.columns.tolist()), "travel_matrix_df columns"
    )

    if len(set(row_index_ids)) != len(row_index_ids):
        raise ValueError("Duplicate row labels found in travel_matrix_df.")
    if len(set(col_ids)) != len(col_ids):
        raise ValueError("Duplicate column labels found in travel_matrix_df.")

    expected_set = set(sorted_locations)
    if set(row_index_ids) != expected_set:
        raise ValueError(
            f"Row IDs in travel_matrix_df ({sorted(row_index_ids)}) do not match "
            f"suitability_df location IDs ({sorted_locations})."
        )
    if set(col_ids) != expected_set:
        raise ValueError(
            f"Column IDs in travel_matrix_df ({sorted(col_ids)}) do not match "
            f"suitability_df location IDs ({sorted_locations})."
        )

    # Align rows and columns to the canonical sorted location order
    matrix = matrix.loc[sorted_locations, sorted_locations]

    if matrix.isna().any().any():
        raise ValueError("Missing distance values found in travel_matrix_df.")

    # Validate numeric, finite, non-negative entries
    numeric_values = np.zeros((len(sorted_locations), len(sorted_locations)), dtype=float)
    for r_idx, row_loc in enumerate(sorted_locations):
        for c_idx, col_loc in enumerate(sorted_locations):
            raw_dist = matrix.iloc[r_idx, c_idx]
            if not _is_valid_number(raw_dist):
                raise ValueError(
                    f"Non-numeric travel distance {raw_dist!r} from '{row_loc}' to '{col_loc}'."
                )
            dist = float(raw_dist)
            if dist < 0.0:
                raise ValueError(
                    f"Travel distance from '{row_loc}' to '{col_loc}' must be non-negative, "
                    f"got {dist}."
                )
            numeric_values[r_idx, c_idx] = dist

    aligned = pd.DataFrame(numeric_values, index=sorted_locations, columns=sorted_locations)

    # Validate zero diagonal
    for loc in sorted_locations:
        diag_val = aligned.loc[loc, loc]
        if abs(diag_val) > MATRIX_TOLERANCE:
            raise ValueError(
                f"Travel matrix diagonal must be 0, got {diag_val} for location '{loc}'."
            )

    # Note: Asymmetry (d(A, B) != d(B, A)) is intentionally allowed to support
    # directional road-network distances (e.g., one-way roads from OSRM).
    return aligned


# ---------------------------------------------------------------------------
# Core Model Helpers
# ---------------------------------------------------------------------------


def _compute_monthly_reward(
    forage_score: float,
    suitability_score: float,
    alpha: float,
    beta: float,
) -> float:
    """Compute monthly reward R(m, l) = alpha * F(m, l) + beta * S(l)."""
    return alpha * forage_score + beta * suitability_score


def _compute_transition_cost(
    from_location: str,
    to_location: str,
    distance_km: float,
    max_distance: float,
    lambda_distance: float,
    lambda_migration: float,
) -> float:
    """Compute transition cost C(i, j) between two locations."""
    if from_location == to_location:
        return 0.0

    normalized_distance = (distance_km / max_distance) if max_distance > 0.0 else 0.0
    migration_indicator = 1.0
    return lambda_distance * normalized_distance + lambda_migration * migration_indicator


def _is_better_previous(
    candidate_score: float,
    candidate_prev: str,
    best_score: float,
    best_prev: str | None,
    current_location: str,
) -> bool:
    """Compare candidate previous location against current best with deterministic tie-breaking.

    Tie-breaking rules (within TIE_TOLERANCE):
    1. Prefer staying at current_location (candidate_prev == current_location).
    2. Otherwise, prefer the lexicographically smaller location_id.
    """
    if best_prev is None:
        return True
    if candidate_score > best_score + TIE_TOLERANCE:
        return True
    if abs(candidate_score - best_score) <= TIE_TOLERANCE:
        if candidate_prev == current_location and best_prev != current_location:
            return True
        if best_prev == current_location and candidate_prev != current_location:
            return False
        return candidate_prev < best_prev
    return False


# ---------------------------------------------------------------------------
# Dynamic Programming Optimizer
# ---------------------------------------------------------------------------


def optimize_apiary_schedule(
    suitability_df: pd.DataFrame,
    flowering_df: pd.DataFrame,
    travel_matrix_df: pd.DataFrame,
    alpha: float = 0.6,
    beta: float = 0.4,
    lambda_distance: float = 0.2,
    lambda_migration: float = 0.1,
    initial_location: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Find the globally optimal seasonal apiary schedule using Dynamic Programming.

    Parameters
    ----------
    suitability_df : pd.DataFrame
        Must contain columns ``location_id`` and ``suitability_score`` in [0, 1].
    flowering_df : pd.DataFrame
        Must contain columns ``location_id``, ``month``, and ``forage_score`` in [0, 1].
    travel_matrix_df : pd.DataFrame
        Square, non-negative distance matrix (km) with zero diagonal. May be
        asymmetric to represent directional road-network distances. May have
        ``location_id`` as its index or as a column.
    alpha : float, default=0.6
        Weight for monthly forage score (alpha >= 0, alpha + beta == 1).
    beta : float, default=0.4
        Weight for location suitability score (beta >= 0, alpha + beta == 1).
    lambda_distance : float, default=0.2
        Non-negative penalty weight for normalized travel distance.
    lambda_migration : float, default=0.1
        Non-negative fixed penalty weight incurred on each migration event.
    initial_location : str | None, default=None
        Optional starting location prior to Month 1.

    Returns
    -------
    tuple[pd.DataFrame, dict[str, Any]]
        ``(schedule_df, summary_dict)`` where ``schedule_df`` has one row per month
        and ``summary_dict`` contains aggregated schedule metrics.
    """
    # 1. Validate inputs and parameters
    alpha_f, beta_f, lam_dist_f, lam_mig_f = _validate_weights(
        alpha, beta, lambda_distance, lambda_migration
    )
    suitability_map = _validate_suitability_df(suitability_df)
    sorted_locations = sorted(suitability_map.keys())
    months, forage_map = _validate_flowering_df(flowering_df, set(sorted_locations))
    aligned_travel_df = _validate_travel_matrix_df(travel_matrix_df, sorted_locations)

    if initial_location is not None:
        if not isinstance(initial_location, str) or initial_location not in suitability_map:
            raise ValueError(
                f"initial_location {initial_location!r} is not in the candidate location set "
                f"{sorted_locations}."
            )

    # Precompute maximum distance D_max for distance normalization
    max_distance = float(aligned_travel_df.to_numpy().max())

    # 2. Initialize DP and backpointer tables: DP[month][location]
    dp: dict[int, dict[str, float]] = {m: {} for m in months}
    backpointer: dict[int, dict[str, str | None]] = {m: {} for m in months}

    # 3. Base Case (Month 1)
    first_month = months[0]
    for loc in sorted_locations:
        reward = _compute_monthly_reward(
            forage_map[(first_month, loc)], suitability_map[loc], alpha_f, beta_f
        )
        if initial_location is None:
            dp[first_month][loc] = reward
            backpointer[first_month][loc] = None
        else:
            dist_km = float(aligned_travel_df.loc[initial_location, loc])
            init_cost = _compute_transition_cost(
                initial_location, loc, dist_km, max_distance, lam_dist_f, lam_mig_f
            )
            dp[first_month][loc] = reward - init_cost
            backpointer[first_month][loc] = initial_location

    # 4. DP Recurrence (Months 2 .. M)
    for month in months[1:]:
        prev_month = month - 1
        for curr_loc in sorted_locations:
            reward = _compute_monthly_reward(
                forage_map[(month, curr_loc)], suitability_map[curr_loc], alpha_f, beta_f
            )

            best_prev: str | None = None
            best_transition_value = -float("inf")

            for prev_loc in sorted_locations:
                dist_km = float(aligned_travel_df.loc[prev_loc, curr_loc])
                trans_cost = _compute_transition_cost(
                    prev_loc, curr_loc, dist_km, max_distance, lam_dist_f, lam_mig_f
                )
                candidate_value = dp[prev_month][prev_loc] - trans_cost

                if _is_better_previous(
                    candidate_value, prev_loc, best_transition_value, best_prev, curr_loc
                ):
                    best_transition_value = candidate_value
                    best_prev = prev_loc

            dp[month][curr_loc] = reward + best_transition_value
            backpointer[month][curr_loc] = best_prev

    # 5. Select Best Final Location (lexicographically smallest on tie)
    last_month = months[-1]
    best_final_loc = sorted_locations[0]
    best_final_score = dp[last_month][best_final_loc]

    for loc in sorted_locations[1:]:
        score = dp[last_month][loc]
        if score > best_final_score + TIE_TOLERANCE:
            best_final_score = score
            best_final_loc = loc
        elif abs(score - best_final_score) <= TIE_TOLERANCE and loc < best_final_loc:
            best_final_score = score
            best_final_loc = loc

    # 6. Backtrack to Reconstruct Chronological Optimal Sequence
    reversed_sequence: list[str] = []
    curr_loc_trace: str | None = best_final_loc
    for month in reversed(months):
        assert curr_loc_trace is not None
        reversed_sequence.append(curr_loc_trace)
        if month > first_month:
            curr_loc_trace = backpointer[month][curr_loc_trace]

    optimal_sequence = list(reversed(reversed_sequence))

    # 7. Assemble Schedule DataFrame and Summary Dictionary
    schedule_rows: list[dict[str, Any]] = []
    num_migrations = 0

    for idx, month in enumerate(months):
        selected_loc = optimal_sequence[idx]
        forage_val = forage_map[(month, selected_loc)]
        suit_val = suitability_map[selected_loc]
        reward_val = _compute_monthly_reward(forage_val, suit_val, alpha_f, beta_f)

        if idx == 0:
            prev_loc = initial_location
        else:
            prev_loc = optimal_sequence[idx - 1]

        if prev_loc is None:
            travel_dist = 0.0
            trans_cost = 0.0
        else:
            travel_dist = float(aligned_travel_df.loc[prev_loc, selected_loc])
            trans_cost = _compute_transition_cost(
                prev_loc, selected_loc, travel_dist, max_distance, lam_dist_f, lam_mig_f
            )
            if prev_loc != selected_loc:
                num_migrations += 1

        schedule_rows.append(
            {
                "month": month,
                "location_id": selected_loc,
                "forage_score": forage_val,
                "suitability_score": suit_val,
                "monthly_reward": reward_val,
                "previous_location": prev_loc,
                "travel_distance": travel_dist,
                "transition_cost": trans_cost,
                "cumulative_score": dp[month][selected_loc],
            }
        )

    schedule_df = pd.DataFrame(schedule_rows, columns=SCHEDULE_COLUMNS)
    # Preserve Python None (instead of NaN) for Month 1 when no initial_location is supplied
    schedule_df["previous_location"] = pd.Series(
        [row["previous_location"] for row in schedule_rows], dtype=object
    )

    total_reward = float(schedule_df["monthly_reward"].sum())
    total_transition_cost = float(schedule_df["transition_cost"].sum())
    total_objective_score = float(total_reward - total_transition_cost)
    total_travel_distance = float(schedule_df["travel_distance"].sum())

    summary_dict = {
        "total_objective_score": total_objective_score,
        "total_reward": total_reward,
        "total_transition_cost": total_transition_cost,
        "total_travel_distance": total_travel_distance,
        "num_migrations": num_migrations,
    }

    return schedule_df, summary_dict


# ---------------------------------------------------------------------------
# Sample Dataset Runner (Temporary Provisional Suitability for Testing Only)
# ---------------------------------------------------------------------------


def run_sample_optimization(
    base_dir: Path | None = None,
    save_output: bool = True,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run the DP optimizer on the simulated sample datasets in data/.

    NOTE (Temporary Test Calculation):
        Until ``suitability.py`` is implemented, this helper computes a
        provisional suitability score as the equal-weight average of
        ``climate_score``, ``landcover_score``, and ``accessibility_score``
        from ``data/locations.csv`` without modifying ``locations.csv``.
        All outputs are for testing only and are NOT real-world apiary
        recommendations.
    """
    project_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
    data_dir = project_dir / "data"
    results_dir = project_dir / "results"

    locations_df = pd.read_csv(data_dir / "locations.csv")
    flowering_df = pd.read_csv(data_dir / "flowering_calendar.csv")
    travel_matrix_df = pd.read_csv(data_dir / "travel_matrix.csv", index_col=0)

    # Temporary provisional suitability calculation (equal-weight average)
    suitability_df = pd.DataFrame(
        {
            "location_id": locations_df["location_id"],
            "suitability_score": locations_df[
                ["climate_score", "landcover_score", "accessibility_score"]
            ].mean(axis=1),
        }
    )

    schedule_df, summary = optimize_apiary_schedule(
        suitability_df=suitability_df,
        flowering_df=flowering_df,
        travel_matrix_df=travel_matrix_df,
    )

    if save_output:
        results_dir.mkdir(parents=True, exist_ok=True)
        schedule_df.to_csv(results_dir / "optimized_schedule.csv", index=False)

    return schedule_df, summary


if __name__ == "__main__":
    print("=== Seasonal Apiary Planner — Sample Dataset Test Run ===")
    print(
        "NOTE: Using simulated sample datasets and a TEMPORARY provisional suitability\n"
        "score (equal-weight mean of climate_score, landcover_score, accessibility_score).\n"
        "Output is for algorithm testing only — NOT a real-world apiary recommendation.\n"
    )
    sample_schedule, sample_summary = run_sample_optimization(save_output=True)
    print(sample_schedule.to_string(index=False))
    print("\nSummary:")
    for key, value in sample_summary.items():
        if isinstance(value, float):
            print(f"  {key}: {value:.6f}")
        else:
            print(f"  {key}: {value}")
    print("\nSaved test schedule to: results/optimized_schedule.csv")
