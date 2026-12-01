"""Generate month-by-month schedule comparisons and PNG charts for Greedy vs DP.

Uses actual outputs from ``baseline.greedy_baseline`` and
``optimizer.optimize_apiary_schedule`` evaluated through
``evaluation.compare_algorithms`` on the simulated sample datasets in ``data/``.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from evaluation import compare_algorithms
from suitability import calculate_suitability


def build_monthly_comparison(
    greedy_df: pd.DataFrame,
    dp_df: pd.DataFrame,
) -> pd.DataFrame:
    """Merge Greedy and DP 12-month schedules side-by-side by month."""
    merged = pd.merge(
        greedy_df,
        dp_df,
        on="month",
        suffixes=("_greedy", "_dp"),
        how="inner",
    ).sort_values("month")

    table = pd.DataFrame(
        {
            "month": merged["month"].astype(int),
            "greedy_location": merged["location_id_greedy"],
            "dp_location": merged["location_id_dp"],
            "same_location": merged["location_id_greedy"] == merged["location_id_dp"],
            "greedy_forage": merged["forage_score_greedy"].round(4),
            "dp_forage": merged["forage_score_dp"].round(4),
            "greedy_reward": merged["monthly_reward_greedy"].round(6),
            "dp_reward": merged["monthly_reward_dp"].round(6),
            "greedy_travel_km": merged["travel_distance_greedy"].round(4),
            "dp_travel_km": merged["travel_distance_dp"].round(4),
            "greedy_transition_cost": merged["transition_cost_greedy"].round(6),
            "dp_transition_cost": merged["transition_cost_dp"].round(6),
            "greedy_cumulative_score": merged["cumulative_score_greedy"].round(6),
            "dp_cumulative_score": merged["cumulative_score_dp"].round(6),
            "dp_minus_greedy_cumulative": (
                merged["cumulative_score_dp"] - merged["cumulative_score_greedy"]
            ).round(6),
        }
    )
    return table.reset_index(drop=True)


def _add_bar_labels(ax: plt.Axes, bars, fmt: str) -> None:
    """Attach numeric value labels above bar patches."""
    for bar in bars:
        height = bar.get_height()
        ax.annotate(
            fmt.format(height),
            xy=(bar.get_x() + bar.get_width() / 2.0, height),
            xytext=(0, 4),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )


def plot_core_metrics(
    std_comp: pd.DataFrame,
    road_comp: pd.DataFrame,
    output_path: Path,
) -> None:
    """Save 3-panel bar chart for objective score, travel distance, and migrations."""
    scenarios = ["Standard Matrix", "Road Matrix"]
    greedy_rows = [
        std_comp.loc[std_comp["algorithm"] == "Greedy Baseline"].iloc[0],
        road_comp.loc[road_comp["algorithm"] == "Greedy Baseline"].iloc[0],
    ]
    dp_rows = [
        std_comp.loc[std_comp["algorithm"] == "Dynamic Programming (DP)"].iloc[0],
        road_comp.loc[road_comp["algorithm"] == "Dynamic Programming (DP)"].iloc[0],
    ]

    metrics = [
        ("total_objective_score", "Total Objective Score\n(Higher is Better)", "{:.3f}", (0, 11.8)),
        ("total_travel_distance_km", "Total Travel Distance (km)", "{:.1f}", (0, 620)),
        ("num_migrations", "Number of Migrations", "{:.0f}", (0, 3.5)),
    ]

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 5.0))
    x = np.arange(len(scenarios))
    width = 0.34

    for ax, (col, title, fmt, ylim) in zip(axes, metrics):
        g_vals = [float(r[col]) for r in greedy_rows]
        d_vals = [float(r[col]) for r in dp_rows]

        bars_g = ax.bar(x - width / 2, g_vals, width, label="Greedy Baseline", color="#4C78A8")
        bars_d = ax.bar(x + width / 2, d_vals, width, label="Dynamic Programming (DP)", color="#F58518")

        _add_bar_labels(ax, bars_g, fmt)
        _add_bar_labels(ax, bars_d, fmt)

        ax.set_title(title, fontsize=10.5, fontweight="bold", pad=10)
        ax.set_xticks(x)
        ax.set_xticklabels(scenarios, fontsize=9.5)
        ax.set_ylim(*ylim)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.96),
        ncol=2,
        frameon=True,
        fontsize=9.5,
    )
    fig.suptitle(
        "Greedy Baseline vs. Dynamic Programming — Performance Metrics (Simulated Sample Data)",
        fontsize=12,
        fontweight="bold",
        y=1.04,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.90])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_execution_time(
    std_comp: pd.DataFrame,
    road_comp: pd.DataFrame,
    output_path: Path,
) -> None:
    """Save a separate bar chart for execution time (ms) measured via perf_counter()."""
    scenarios = ["Standard Matrix", "Road Matrix"]
    g_times = [
        float(std_comp.loc[std_comp["algorithm"] == "Greedy Baseline", "execution_time_ms"].iloc[0]),
        float(road_comp.loc[road_comp["algorithm"] == "Greedy Baseline", "execution_time_ms"].iloc[0]),
    ]
    d_times = [
        float(
            std_comp.loc[
                std_comp["algorithm"] == "Dynamic Programming (DP)", "execution_time_ms"
            ].iloc[0]
        ),
        float(
            road_comp.loc[
                road_comp["algorithm"] == "Dynamic Programming (DP)", "execution_time_ms"
            ].iloc[0]
        ),
    ]

    fig, ax = plt.subplots(figsize=(6.8, 4.4))
    x = np.arange(len(scenarios))
    width = 0.32

    bars_g = ax.bar(x - width / 2, g_times, width, label="Greedy Baseline", color="#4C78A8")
    bars_d = ax.bar(x + width / 2, d_times, width, label="Dynamic Programming (DP)", color="#F58518")

    _add_bar_labels(ax, bars_g, "{:.2f} ms")
    _add_bar_labels(ax, bars_d, "{:.2f} ms")

    max_val = max(g_times + d_times)
    ax.set_ylim(0, max_val * 1.28)
    ax.set_ylabel("Execution Time (milliseconds)", fontsize=10)
    ax.set_title(
        "Algorithm Execution Time Comparison\n(Simulated Sample Data: 4 Locations × 12 Months)",
        fontsize=11,
        fontweight="bold",
        pad=10,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(scenarios, fontsize=9.5)
    ax.legend(loc="upper right", frameon=True, fontsize=9)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_monthly_trajectory(
    std_monthly: pd.DataFrame,
    road_monthly: pd.DataFrame,
    output_path: Path,
) -> None:
    """Save a 2-panel chart showing 12-month cumulative objective score progression."""
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.6), sharey=True)
    datasets = [
        ("Standard Matrix (travel_matrix.csv)", std_monthly),
        ("Directional Road Matrix (travel_matrix_road.csv)", road_monthly),
    ]

    for ax, (title, df) in zip(axes, datasets):
        months = df["month"]
        ax.plot(
            months,
            df["greedy_cumulative_score"],
            marker="o",
            linewidth=2,
            label="Greedy Baseline",
            color="#4C78A8",
        )
        ax.plot(
            months,
            df["dp_cumulative_score"],
            marker="s",
            linewidth=2,
            label="Dynamic Programming (DP)",
            color="#F58518",
        )
        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xlabel("Month", fontsize=9.5)
        ax.set_xticks(range(1, 13))
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    axes[0].set_ylabel("Cumulative Objective Score", fontsize=9.5)
    axes[0].legend(loc="upper left", frameon=True, fontsize=8.5)
    fig.suptitle(
        "Month-by-Month Cumulative Objective Score Progression (Simulated Sample Data)",
        fontsize=12,
        fontweight="bold",
        y=1.02,
    )
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def main(base_dir: Path | None = None) -> None:
    """Run comparisons for standard and road matrices and save CSVs and PNG charts."""
    project_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
    data_dir = project_dir / "data"
    results_dir = project_dir / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    locations_df = pd.read_csv(data_dir / "locations.csv")
    flowering_df = pd.read_csv(data_dir / "flowering_calendar.csv")
    suitability_df = calculate_suitability(locations_df)

    std_travel_df = pd.read_csv(data_dir / "travel_matrix.csv", index_col=0)
    road_travel_df = pd.read_csv(data_dir / "travel_matrix_road.csv", index_col=0)

    std_comp, std_schedules = compare_algorithms(
        suitability_df=suitability_df,
        flowering_df=flowering_df,
        travel_matrix_df=std_travel_df,
        output_csv_path=results_dir / "algorithm_comparison.csv",
    )
    road_comp, road_schedules = compare_algorithms(
        suitability_df=suitability_df,
        flowering_df=flowering_df,
        travel_matrix_df=road_travel_df,
        output_csv_path=results_dir / "algorithm_comparison_road.csv",
    )

    std_monthly = build_monthly_comparison(
        std_schedules["greedy"], std_schedules["dynamic_programming"]
    )
    road_monthly = build_monthly_comparison(
        road_schedules["greedy"], road_schedules["dynamic_programming"]
    )

    std_monthly.to_csv(results_dir / "schedule_comparison_standard.csv", index=False)
    road_monthly.to_csv(results_dir / "schedule_comparison_road.csv", index=False)

    plot_core_metrics(std_comp, road_comp, results_dir / "comparison_metrics.png")
    plot_execution_time(std_comp, road_comp, results_dir / "comparison_execution_time.png")
    plot_monthly_trajectory(std_monthly, road_monthly, results_dir / "monthly_trajectory.png")

    print("=== Seasonal Apiary Planner — Detailed Comparison (Simulated Sample Data) ===")
    print("NOTE: All outputs below use illustrative/simulated CSV data in data/.\n")

    print("--- 1. Standard Matrix: Overall Metrics (travel_matrix.csv) ---")
    print(std_comp.to_string(index=False))
    print("\n--- 2. Standard Matrix: Month-by-Month Schedule Comparison ---")
    print(
        std_monthly[
            [
                "month",
                "greedy_location",
                "dp_location",
                "same_location",
                "greedy_travel_km",
                "dp_travel_km",
                "greedy_cumulative_score",
                "dp_cumulative_score",
                "dp_minus_greedy_cumulative",
            ]
        ].to_string(index=False)
    )

    print("\n--- 3. Directional Road Matrix: Overall Metrics (travel_matrix_road.csv) ---")
    print(road_comp.to_string(index=False))
    print("\n--- 4. Directional Road Matrix: Month-by-Month Schedule Comparison ---")
    print(
        road_monthly[
            [
                "month",
                "greedy_location",
                "dp_location",
                "same_location",
                "greedy_travel_km",
                "dp_travel_km",
                "greedy_cumulative_score",
                "dp_cumulative_score",
                "dp_minus_greedy_cumulative",
            ]
        ].to_string(index=False)
    )

    print("\nSaved files in results/:")
    for fname in [
        "algorithm_comparison.csv",
        "algorithm_comparison_road.csv",
        "schedule_comparison_standard.csv",
        "schedule_comparison_road.csv",
        "comparison_metrics.png",
        "comparison_execution_time.png",
        "monthly_trajectory.png",
    ]:
        print(f"  - results/{fname}")


if __name__ == "__main__":
    main()
