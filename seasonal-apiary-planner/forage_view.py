"""Visualisation helpers for the seasonal forage calendar.

Plotly is used for the charts; Streamlit is imported lazily inside
:func:`render_forage_heatmap` so that the chart-building functions can be used
(and tested) without a Streamlit runtime.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from forage import (
    CALENDAR_COLUMNS,
    MONTH_NAMES,
    MONTH_NUMBERS,
    month_name,
)

HEATMAP_COLORSCALE = "YlGn"

# Thresholds used to label the monthly summary in plain language.
AVAILABILITY_THRESHOLDS = (
    (0.75, "High"),
    (0.50, "Moderate"),
    (0.25, "Low"),
    (0.0, "Very low"),
)


def _calendar_matrix(calendar: pd.DataFrame, locations: pd.DataFrame | None):
    """Pivot the calendar into a locations x months matrix plus row labels."""

    missing = [column for column in CALENDAR_COLUMNS if column not in calendar.columns]
    if missing:
        raise ValueError(f"Calendar is missing required columns: {missing}")
    if calendar.empty:
        raise ValueError("Calendar must contain at least one record.")

    matrix = (
        calendar.pivot(index="location_id", columns="month", values="forage_score")
        .reindex(columns=list(MONTH_NUMBERS))
        .sort_index()
    )

    if locations is not None and not locations.empty:
        order = [lid for lid in locations["location_id"] if lid in matrix.index]
        order += [lid for lid in matrix.index if lid not in order]
        matrix = matrix.reindex(order)

        name_lookup = dict(zip(locations["location_id"], locations["name"]))
    else:
        name_lookup = {}

    labels = [f"{location_id} — {name_lookup.get(location_id, '')}".strip(" —") for location_id in matrix.index]
    return matrix, labels


def get_location_extremes(calendar: pd.DataFrame, location_id: str) -> dict:
    """Return the best and worst month for one location."""

    rows = calendar.loc[calendar["location_id"] == location_id]
    if rows.empty:
        raise ValueError(f"No calendar records found for location: {location_id}")

    rows = rows.sort_values("forage_score", ascending=False)
    best = rows.iloc[0]
    worst = rows.iloc[-1]

    return {
        "location_id": location_id,
        "highest_month": int(best["month"]),
        "highest_month_name": month_name(int(best["month"])),
        "highest_score": float(best["forage_score"]),
        "lowest_month": int(worst["month"]),
        "lowest_month_name": month_name(int(worst["month"])),
        "lowest_score": float(worst["forage_score"]),
        "annual_mean": float(rows["forage_score"].mean()),
    }


def create_forage_heatmap(
    calendar: pd.DataFrame,
    locations: pd.DataFrame | None = None,
    title: str = "Monthly forage availability by candidate apiary location",
) -> go.Figure:
    """Build a locations-by-month heatmap of forage scores.

    Rows are candidate locations, columns are January to December, and the
    colour scale runs from 0 (no documented forage) to 1 (peak forage in the
    study area). Hovering a cell shows the location, month and score.
    """

    matrix, labels = _calendar_matrix(calendar, locations)

    figure = go.Figure(
        data=go.Heatmap(
            z=matrix.to_numpy(dtype=float),
            x=list(MONTH_NAMES),
            y=labels,
            colorscale=HEATMAP_COLORSCALE,
            zmin=0.0,
            zmax=1.0,
            xgap=2,
            ygap=2,
            colorbar=dict(title=dict(text="Forage<br>score"), thickness=14, len=0.75),
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Month: %{x}<br>"
                "Forage score: %{z:.3f}"
                "<extra></extra>"
            ),
        )
    )

    figure.update_layout(
        title=dict(text=title, x=0.01, xanchor="left"),
        xaxis=dict(title="Month", side="bottom", tickmode="array", tickvals=list(MONTH_NAMES)),
        yaxis=dict(title="Candidate apiary location", autorange="reversed"),
        template="plotly_white",
        height=max(320, 110 + 74 * len(labels)),
        margin=dict(l=10, r=10, t=70, b=50),
    )

    return figure


def render_forage_heatmap(figure: go.Figure, use_container_width: bool = True) -> None:
    """Render a heatmap inside a Streamlit app."""

    import streamlit as st  # imported lazily so the module works without Streamlit

    st.plotly_chart(figure, use_container_width=use_container_width)


def create_forage_trend_chart(
    calendar: pd.DataFrame,
    location_id: str,
    locations: pd.DataFrame | None = None,
) -> go.Figure:
    """Build a monthly forage trend line for a single location."""

    rows = calendar.loc[calendar["location_id"] == location_id].sort_values("month")
    if rows.empty:
        raise ValueError(f"No calendar records found for location: {location_id}")

    rows = rows.set_index("month").reindex(list(MONTH_NUMBERS)).reset_index()

    label = location_id
    if locations is not None and not locations.empty:
        match = locations.loc[locations["location_id"] == location_id, "name"]
        if not match.empty:
            label = f"{location_id} — {match.iloc[0]}"

    figure = go.Figure(
        data=go.Scatter(
            x=list(MONTH_NAMES),
            y=rows["forage_score"].to_numpy(dtype=float),
            mode="lines+markers",
            line=dict(width=3, color="#2f7d32"),
            marker=dict(size=8),
            fill="tozeroy",
            fillcolor="rgba(47, 125, 50, 0.16)",
            hovertemplate="<b>%{x}</b><br>Forage score: %{y:.3f}<extra></extra>",
            name=label,
        )
    )

    figure.update_layout(
        title=dict(text=f"Monthly forage trend — {label}", x=0.01, xanchor="left"),
        xaxis=dict(title="Month", tickmode="array", tickvals=list(MONTH_NAMES)),
        yaxis=dict(title="Forage score", range=[0, 1.05], tickformat=".2f"),
        template="plotly_white",
        height=380,
        margin=dict(l=10, r=10, t=70, b=50),
        showlegend=False,
    )

    return figure


def _availability_level(score: float) -> str:
    for threshold, label in AVAILABILITY_THRESHOLDS:
        if score >= threshold:
            return label
    return AVAILABILITY_THRESHOLDS[-1][1]


def get_monthly_forage_summary(calendar: pd.DataFrame) -> pd.DataFrame:
    """Summarise forage scores by month across all candidate locations.

    Returns one row per month with the average, minimum and maximum score and a
    plain-language availability level, ordered January to December.
    """

    missing = [column for column in CALENDAR_COLUMNS if column not in calendar.columns]
    if missing:
        raise ValueError(f"Calendar is missing required columns: {missing}")
    if calendar.empty:
        raise ValueError("Calendar must contain at least one record.")

    summary = (
        calendar.groupby("month")["forage_score"]
        .agg(average_score="mean", lowest_score="min", highest_score="max")
        .reindex(list(MONTH_NUMBERS))
        .reset_index()
    )
    summary["month_name"] = [month_name(month) for month in summary["month"]]
    summary["availability_level"] = [
        _availability_level(float(score)) for score in summary["average_score"]
    ]
    summary[["average_score", "lowest_score", "highest_score"]] = summary[
        ["average_score", "lowest_score", "highest_score"]
    ].round(3)

    return summary[
        ["month", "month_name", "average_score", "lowest_score", "highest_score", "availability_level"]
    ]
