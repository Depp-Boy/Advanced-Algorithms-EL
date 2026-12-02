"""Evaluation and comparison module for Seasonal Apiary Planner schedules.

Provides:
- Schedule feasibility validation (location IDs, months 1..12, completeness,
  travel distances, and optional movement restrictions).
- Objective and operational metric computation (monthly reward, transition cost,
  net objective score, travel distance, migration count, and execution time via
  ``time.perf_counter()``).
- Fair side-by-side comparison between ``baseline.greedy_baseline`` and
  Arya's ``optimizer.optimize_apiary_schedule`` on identical inputs.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from baseline import (
    _is_valid_number,
    _validate_flowering,
    _validate_movement_limits,
    _validate_suitability,
    _validate_travel_matrix,
    _validate_weights,
    calculate_location_score,
    calculate_travel_cost,
    greedy_baseline,
)
from optimizer import optimize_apiary_schedule
from suitability import calculate_suitability

DISTANCE_TOLERANCE = 1e-6

COMPARISON_COLUMNS = [
    "algorithm",
    "total_reward",
    "total_transition_cost",
    "total_objective_score",
    "total_travel_distance_km",
    "num_migrations",
    "execution_time_sec",
    "execution_time_ms",
    "feasible",
    "feasibility_status",
]


# ---------------------------------------------------------------------------
# Schedule Feasibility Validation
# ---------------------------------------------------------------------------


def _is_missing_prev(value: Any) -> bool:
    """Return True if a previous_location cell represents no prior site."""
    return value is None or pd.isna(value)


def check_schedule_feasibility(
    schedule_df: pd.DataFrame,
    suitability_df: pd.DataFrame,
    flowering_df: pd.DataFrame,
    travel_matrix_df: pd.DataFrame,
    require_complete_year: bool = True,
    initial_location: str | None = None,
    max_travel_distance: float | None = None,
    min_stay_months: int | None = None,
    max_migrations: int | None = None,
) -> tuple[bool, list[str]]:
    """Verify whether a generated schedule satisfies all structural and domain rules.

    Checks:
    - Non-empty DataFrame with ``month`` and ``location_id`` columns.
    - Valid month integers in 1..12, no duplicates, chronological order, and
      completeness (all 12 months when ``require_complete_year=True``).
    - Every ``location_id`` exists in ``suitability_df`` and has forage data.
    - Travel distances match ``travel_matrix_df`` (if ``travel_distance`` is present)
      and are finite and non-negative.
    - Optional movement restrictions (``max_travel_distance``, ``min_stay_months``,
      ``max_migrations``) when configured.

    Returns
    -------
    tuple[bool, list[str]]
        ``(is_feasible, issues)`` where ``issues`` is empty when feasible.
    """
    suitability_map = _validate_suitability(suitability_df)
    sorted_locations = sorted(suitability_map.keys())
    expected_months, forage_map = _validate_flowering(flowering_df, set(sorted_locations))
    aligned_travel_df = _validate_travel_matrix(travel_matrix_df, sorted_locations)
    _validate_movement_limits(max_travel_distance, min_stay_months, max_migrations)

    if initial_location is not None and initial_location not in suitability_map:
        raise ValueError(f"initial_location {initial_location!r} is not in {sorted_locations}.")

    issues: list[str] = []

    if not isinstance(schedule_df, pd.DataFrame) or schedule_df.empty:
        return False, ["Schedule is empty or not a pandas DataFrame."]

    for col in ("month", "location_id"):
        if col not in schedule_df.columns:
            issues.append(f"Schedule is missing required column '{col}'.")
    if issues:
        return False, issues

    has_prev_col = "previous_location" in schedule_df.columns
    has_dist_col = "travel_distance" in schedule_df.columns

    seen_months: list[int] = []
    prev_loc = initial_location
    # Treat initial_location as the pre-Month-1 position (0 completed stay months so far)
    consecutive_stay = 0
    migrations = 0

    for row_idx, row in schedule_df.reset_index(drop=True).iterrows():
        raw_month = row["month"]
        loc_id = row["location_id"]

        # 1. Validate month in 1..12
        month_valid = (
            _is_valid_number(raw_month)
            and float(raw_month) == int(raw_month)
            and 1 <= int(raw_month) <= 12
        )
        if not month_valid:
            issues.append(f"Row {row_idx}: invalid month {raw_month!r} (must be integer 1..12).")
            month_val: int | None = None
        else:
            month_val = int(raw_month)
            if month_val in seen_months:
                issues.append(f"Row {row_idx}: duplicate month {month_val}.")
            seen_months.append(month_val)

        # 2. Validate location_id and forage availability
        loc_valid = isinstance(loc_id, str) and loc_id in suitability_map
        if not loc_valid:
            issues.append(f"Row {row_idx}: unknown location_id {loc_id!r}.")
        elif month_val is not None and (month_val, loc_id) not in forage_map:
            issues.append(
                f"Row {row_idx}: missing forage_score for ('{loc_id}', month {month_val})."
            )

        # 3. Validate previous_location consistency if column is provided
        if has_prev_col:
            recorded_prev = row["previous_location"]
            if prev_loc is None:
                if not _is_missing_prev(recorded_prev):
                    issues.append(
                        f"Row {row_idx}: expected empty previous_location, got {recorded_prev!r}."
                    )
            elif recorded_prev != prev_loc:
                issues.append(
                    f"Row {row_idx}: expected previous_location {prev_loc!r}, got {recorded_prev!r}."
                )

        # 4. Validate travel distance and movement restrictions
        if loc_valid and (prev_loc is None or prev_loc in suitability_map):
            expected_dist = (
                0.0 if prev_loc is None else float(aligned_travel_df.loc[prev_loc, loc_id])
            )
            if expected_dist < 0.0:
                issues.append(f"Row {row_idx}: negative travel distance {expected_dist}.")

            if has_dist_col:
                raw_dist = row["travel_distance"]
                if not _is_valid_number(raw_dist) or float(raw_dist) < 0.0:
                    issues.append(f"Row {row_idx}: invalid travel_distance {raw_dist!r}.")
                elif abs(float(raw_dist) - expected_dist) > DISTANCE_TOLERANCE:
                    issues.append(
                        f"Row {row_idx}: travel_distance {raw_dist} != expected {expected_dist}."
                    )

            if prev_loc is not None and prev_loc != loc_id:
                if max_travel_distance is not None and expected_dist > max_travel_distance:
                    issues.append(
                        f"Month {month_val}: move {prev_loc} -> {loc_id} ({expected_dist} km) "
                        f"exceeds max_travel_distance ({max_travel_distance} km)."
                    )
                if min_stay_months is not None and consecutive_stay < min_stay_months:
                    issues.append(
                        f"Month {month_val}: moved from {prev_loc} after {consecutive_stay} "
                        f"month(s), below min_stay_months ({min_stay_months})."
                    )
                migrations += 1
                consecutive_stay = 1
            else:
                consecutive_stay += 1

        prev_loc = loc_id if loc_valid else None

    # 5. Validate completeness and chronological ordering
    required_months = list(range(1, 13)) if require_complete_year else expected_months
    if sorted(seen_months) != required_months:
        missing_m = sorted(set(required_months) - set(seen_months))
        extra_m = sorted(set(seen_months) - set(required_months))
        issues.append(
            f"Incomplete or mismatched months: missing={missing_m}, unexpected={extra_m}."
        )
    elif seen_months != sorted(seen_months):
        issues.append(f"Months are not in chronological order: {seen_months}.")

    if max_migrations is not None and migrations > max_migrations:
        issues.append(
            f"Total migrations ({migrations}) exceeds max_migrations ({max_migrations})."
        )

    return len(issues) == 0, issues


# ---------------------------------------------------------------------------
# Metric Calculation & Timed Execution
# ---------------------------------------------------------------------------


def evaluate_schedule(
    algorithm_name: str,
    schedule_df: pd.DataFrame,
    suitability_df: pd.DataFrame,
    flowering_df: pd.DataFrame,
    travel_matrix_df: pd.DataFrame,
    execution_time_sec: float = 0.0,
    alpha: float = 0.6,
    beta: float = 0.4,
    lambda_distance: float = 0.2,
    lambda_migration: float = 0.1,
    initial_location: str | None = None,
    require_complete_year: bool = True,
    max_travel_distance: float | None = None,
    min_stay_months: int | None = None,
    max_migrations: int | None = None,
) -> dict[str, Any]:
    """Compute standardized evaluation metrics for any algorithm's schedule."""
    alpha_f, beta_f, lam_dist_f, lam_mig_f = _validate_weights(
        alpha, beta, lambda_distance, lambda_migration
    )
    suitability_map = _validate_suitability(suitability_df)
    sorted_locations = sorted(suitability_map.keys())
    _, forage_map = _validate_flowering(flowering_df, set(sorted_locations))
    aligned_travel_df = _validate_travel_matrix(travel_matrix_df, sorted_locations)
    max_distance = float(aligned_travel_df.to_numpy().max())

    is_feasible, issues = check_schedule_feasibility(
        schedule_df=schedule_df,
        suitability_df=suitability_df,
        flowering_df=flowering_df,
        travel_matrix_df=travel_matrix_df,
        require_complete_year=require_complete_year,
        initial_location=initial_location,
        max_travel_distance=max_travel_distance,
        min_stay_months=min_stay_months,
        max_migrations=max_migrations,
    )

    total_reward = 0.0
    total_transition_cost = 0.0
    total_travel_distance = 0.0
    num_migrations = 0

    if is_feasible:
        prev_loc = initial_location
        for _, row in schedule_df.iterrows():
            month = int(row["month"])
            loc_id = str(row["location_id"])

            reward = calculate_location_score(
                forage_map[(month, loc_id)], suitability_map[loc_id], alpha_f, beta_f
            )
            dist_km = 0.0 if prev_loc is None else float(aligned_travel_df.loc[prev_loc, loc_id])
            trans_cost = calculate_travel_cost(
                prev_loc, loc_id, dist_km, max_distance, lam_dist_f, lam_mig_f
            )

            total_reward += reward
            total_transition_cost += trans_cost
            total_travel_distance += dist_km
            if prev_loc is not None and prev_loc != loc_id:
                num_migrations += 1

            prev_loc = loc_id

        total_objective_score = total_reward - total_transition_cost
        status_text = "Feasible"
    else:
        total_reward = float("nan")
        total_transition_cost = float("nan")
        total_objective_score = float("nan")
        total_travel_distance = float("nan")
        status_text = "Infeasible: " + "; ".join(issues)

    return {
        "algorithm": algorithm_name,
        "total_reward": round(total_reward, 6) if is_feasible else total_reward,
        "total_transition_cost": (
            round(total_transition_cost, 6) if is_feasible else total_transition_cost
        ),
        "total_objective_score": (
            round(total_objective_score, 6) if is_feasible else total_objective_score
        ),
        "total_travel_distance_km": (
            round(total_travel_distance, 4) if is_feasible else total_travel_distance
        ),
        "num_migrations": num_migrations if is_feasible else -1,
        "execution_time_sec": round(float(execution_time_sec), 6),
        "execution_time_ms": round(float(execution_time_sec) * 1000.0, 4),
        "feasible": is_feasible,
        "feasibility_status": status_text,
    }


def measure_algorithm(
    runner_fn: Callable[..., tuple[pd.DataFrame, dict[str, Any]]],
    suitability_df: pd.DataFrame,
    flowering_df: pd.DataFrame,
    travel_matrix_df: pd.DataFrame,
    **kwargs: Any,
) -> tuple[pd.DataFrame, dict[str, Any], float]:
    """Run an algorithm once and measure its wall-clock time using time.perf_counter()."""
    start_time = time.perf_counter()
    schedule_df, summary_dict = runner_fn(
        suitability_df=suitability_df,
        flowering_df=flowering_df,
        travel_matrix_df=travel_matrix_df,
        **kwargs,
    )
    elapsed_sec = time.perf_counter() - start_time
    return schedule_df, summary_dict, elapsed_sec


# ---------------------------------------------------------------------------
# Side-by-Side Comparison
# ---------------------------------------------------------------------------


def compare_algorithms(
    suitability_df: pd.DataFrame,
    flowering_df: pd.DataFrame,
    travel_matrix_df: pd.DataFrame,
    alpha: float = 0.6,
    beta: float = 0.4,
    lambda_distance: float = 0.2,
    lambda_migration: float = 0.1,
    initial_location: str | None = None,
    require_complete_year: bool = True,
    output_csv_path: str | Path | None = None,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Run Greedy baseline and DP optimizer on identical inputs and compare metrics."""
    shared_kwargs = {
        "alpha": alpha,
        "beta": beta,
        "lambda_distance": lambda_distance,
        "lambda_migration": lambda_migration,
        "initial_location": initial_location,
    }

    greedy_schedule, _, greedy_time = measure_algorithm(
        greedy_baseline, suitability_df, flowering_df, travel_matrix_df, **shared_kwargs
    )
    dp_schedule, _, dp_time = measure_algorithm(
        optimize_apiary_schedule, suitability_df, flowering_df, travel_matrix_df, **shared_kwargs
    )

    eval_kwargs = {
        **shared_kwargs,
        "require_complete_year": require_complete_year,
    }
    greedy_metrics = evaluate_schedule(
        "Greedy Baseline",
        greedy_schedule,
        suitability_df,
        flowering_df,
        travel_matrix_df,
        execution_time_sec=greedy_time,
        **eval_kwargs,
    )
    dp_metrics = evaluate_schedule(
        "Dynamic Programming (DP)",
        dp_schedule,
        suitability_df,
        flowering_df,
        travel_matrix_df,
        execution_time_sec=dp_time,
        **eval_kwargs,
    )

    comparison_df = pd.DataFrame([greedy_metrics, dp_metrics], columns=COMPARISON_COLUMNS)

    if output_csv_path is not None:
        out_path = Path(output_csv_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        comparison_df.to_csv(out_path, index=False)

    schedules = {
        "greedy": greedy_schedule,
        "dynamic_programming": dp_schedule,
    }
    return comparison_df, schedules


# ---------------------------------------------------------------------------
# Sample Dataset Runner
# ---------------------------------------------------------------------------


def run_sample_evaluation(
    base_dir: Path | None = None,
    travel_filename: str = "travel_matrix.csv",
    save_csv: bool = True,
    output_filename: str = "algorithm_comparison.csv",
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Compare Greedy and DP on the simulated sample datasets in data/."""
    project_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
    data_dir = project_dir / "data"
    results_dir = project_dir / "results"

    locations_df = pd.read_csv(data_dir / "locations.csv")
    flowering_df = pd.read_csv(data_dir / "flowering_calendar.csv")
    travel_matrix_df = pd.read_csv(data_dir / travel_filename, index_col=0)

    suitability_df = calculate_suitability(locations_df)
    output_path = (results_dir / output_filename) if save_csv else None

    return compare_algorithms(
        suitability_df=suitability_df,
        flowering_df=flowering_df,
        travel_matrix_df=travel_matrix_df,
        output_csv_path=output_path,
    )


if __name__ == "__main__":
    print("=== Seasonal Apiary Planner — Algorithm Evaluation (Simulated Sample Data) ===")
    print("NOTE: Uses illustrative/simulated CSV data in data/; not a field-tested result.\n")

    print("--- 1. Standard Travel Matrix (data/travel_matrix.csv) ---")
    std_comparison, _ = run_sample_evaluation(
        travel_filename="travel_matrix.csv",
        save_csv=True,
        output_filename="algorithm_comparison.csv",
    )
    print(std_comparison.to_string(index=False))
    print("Saved to: results/algorithm_comparison.csv\n")

    print("--- 2. Directional Road Matrix (data/travel_matrix_road.csv) ---")
    road_comparison, _ = run_sample_evaluation(
        travel_filename="travel_matrix_road.csv",
        save_csv=True,
        output_filename="algorithm_comparison_road.csv",
    )
    print(road_comparison.to_string(index=False))
    print("Saved to: results/algorithm_comparison_road.csv")
