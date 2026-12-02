"""Apiculture Location & Seasonal Planning — Interactive Multi-Farmer GIS App.

Map-first Streamlit prototype inspired by Kotovs & Zacepins (Agriculture, 2023):
- Supports 3 full-featured Chikkamagaluru farmers simultaneously:
    * Farmer A (Green) — Central Chikkamagaluru (FA_CKM_A..D)
    * Farmer B (Blue)  — Western/Eastern Chikkamagaluru (FB_CKM_A..D)
    * Farmer C (Red)   — Southern Chikkamagaluru (FC_CKM_A..D)
  Every farmer has full Suitability, Seasonal Forage, What-If Scenario Planning,
  Dynamic Programming Migration Optimization, and DP vs. Greedy Comparison.
- Clicking any farmer's pin on the map automatically switches to that farmer & site.
- Enabling 'Create Apiary / Relocation Spot' lets you drop a new pin for Farmer A, B,
  or C anywhere on the map — immediately adding it into that farmer's live dataset
  and recalculating suitability, forage, DP, and Greedy schedules.
- Also preserves the Karnataka Multi-District Overview mode.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import distance_matrix
import evaluation
import forage
import forage_view
import map_view
import suitability as suitability_module

# ---------------------------------------------------------------------------
# PAGE CONFIGURATION & CONSTANTS
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Apiculture Location & Seasonal Planning",
    page_icon="🐝",
    layout="wide",
    initial_sidebar_state="auto",
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

MONTH_NAMES = [
    "January", "February", "March", "April",
    "May", "June", "July", "August",
    "September", "October", "November", "December",
]
MONTH_SHORT = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

ZONE_LABELS = {
    "9": "Zone 9 — Hilly Zone (Western Ghats)",
    "7": "Zone 7 — Southern Transition Zone",
    "6": "Zone 6 — Southern Dry Zone",
}

STUDY_SCOPES = {
    "Chikkamagaluru Multi-Farmer Local (3 Farmers)": "chikmagaluru_local",
    "Karnataka Multi-District Overview": "karnataka_regional",
}

FARMERS = {
    "Farmer_A": {"label": "Farmer A (Green)", "pill": "🟢 Farmer A (Green)", "color": "green", "hex": "#1a9850", "prefix": "FA"},
    "Farmer_B": {"label": "Farmer B (Blue)",  "pill": "🔵 Farmer B (Blue)",  "color": "blue",  "hex": "#2563eb", "prefix": "FB"},
    "Farmer_C": {"label": "Farmer C (Red)",   "pill": "🔴 Farmer C (Red)",   "color": "red",   "hex": "#dc2626", "prefix": "FC"},
}

FARMER_LABEL_TO_ID = {meta["label"]: fid for fid, meta in FARMERS.items()}

MAP_MODES = {
    "Optimized Migration Route (DP)": "dp_route",
    "Greedy Migration Route": "greedy_route",
    "Farmer Pins & Site Types": "farmer",
    "Location Suitability": "suitability",
    "Monthly Forage Availability": "forage",
}

MAP_MODE_DISPLAY = {
    "Optimized Migration Route (DP)": "🧭 Optimized Route (DP)",
    "Greedy Migration Route": "⚡ Greedy Route",
    "Farmer Pins & Site Types": "📌 Farmer Pins & Types",
    "Location Suitability": "🌿 Location Suitability",
    "Monthly Forage Availability": "🌸 Monthly Forage",
}

SITE_COLORS = {
    # Farmer A
    "FA_CKM_A": "#1b6b46", "FA_CKM_B": "#0284c7", "FA_CKM_C": "#7c3aed", "FA_CKM_D": "#d97706",
    # Farmer B
    "FB_CKM_A": "#1d4ed8", "FB_CKM_B": "#0f766e", "FB_CKM_C": "#7c3aed", "FB_CKM_D": "#d97706",
    # Farmer C
    "FC_CKM_A": "#b91c1c", "FC_CKM_B": "#0284c7", "FC_CKM_C": "#15803d", "FC_CKM_D": "#d97706",
    # Regional
    "LOC_01": "#1b6b46", "LOC_02": "#2e8b57", "LOC_03": "#2563eb", "LOC_04": "#d97706",
}

# Zone-aligned fallback monthly forage profiles for newly clicked user spots
ZONE_FORAGE_PROFILES = {
    "9": [0.32, 0.62, 0.90, 0.72, 0.60, 0.52, 0.44, 0.36, 0.18, 0.14, 0.14, 0.16],
    "7": [0.32, 0.54, 0.78, 0.74, 0.50, 0.34, 0.50, 0.78, 0.82, 0.56, 0.24, 0.20],
    "6": [0.64, 0.52, 0.56, 0.54, 0.30, 0.20, 0.28, 0.66, 0.74, 0.72, 0.72, 0.68],
}


# ---------------------------------------------------------------------------
# CUSTOM STYLING (Polished Presentation-Grade GIS Visual Language)
# ---------------------------------------------------------------------------

st.markdown(
    """
    <style>
    .stApp {
        background-color: #f6f8fa;
    }
    .block-container {
        padding-top: 1.1rem;
        padding-bottom: 2.2rem;
        max-width: 1460px;
    }
    section[data-testid="stSidebar"] {
        background-color: #ffffff;
        border-right: 1px solid #e2e8f0;
    }
    .gis-header {
        background: linear-gradient(125deg, #0c3628 0%, #165940 52%, #1f7454 100%);
        color: #f8fafc;
        padding: 1.1rem 1.45rem;
        border-radius: 14px;
        margin-bottom: 0.95rem;
        box-shadow: 0 6px 20px rgba(12, 54, 40, 0.16);
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.75rem;
    }
    .gis-header h1 {
        margin: 0;
        font-size: 1.58rem;
        font-weight: 700;
        letter-spacing: -0.015em;
        color: #ffffff;
    }
    .gis-header p {
        margin: 0.25rem 0 0 0;
        font-size: 0.9rem;
        color: #d1fae5;
    }
    .gis-header-pill {
        background: rgba(255, 255, 255, 0.15);
        border: 1px solid rgba(255, 255, 255, 0.30);
        color: #ecfdf5;
        padding: 0.35rem 0.9rem;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 600;
        white-space: nowrap;
    }
    div[data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 3px solid #1b6b46;
        border-radius: 12px;
        padding: 0.72rem 0.92rem;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.77rem !important;
        font-weight: 600 !important;
        color: #64748b !important;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: #ffffff;
        border: 1px solid #dbe4ee !important;
        border-radius: 14px !important;
        padding: 0.9rem 1.15rem !important;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
    }
    .gis-badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.01em;
    }
    .badge-high { background: #dcfce7; color: #166534; border: 1px solid #86efac; }
    .badge-medium { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }
    .badge-low { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
    .badge-neutral { background: #e2e8f0; color: #334155; border: 1px solid #cbd5e1; }
    .badge-teal { background: #ccfbf1; color: #115e59; border: 1px solid #5eead4; }
    .badge-blue { background: #dbeafe; color: #1e40af; border: 1px solid #93c5fd; }
    .badge-red { background: #fee2e2; color: #b91c1c; border: 1px solid #fca5a5; }
    .info-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 1.05rem 1.15rem;
        height: 100%;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }
    .info-card-title {
        font-size: 0.76rem;
        text-transform: uppercase;
        letter-spacing: 0.07em;
        color: #64748b;
        font-weight: 700;
        margin-bottom: 0.5rem;
    }
    .section-title {
        font-size: 1.16rem;
        font-weight: 700;
        color: #0f172a;
        margin: 0.15rem 0 0.15rem 0;
    }
    .section-subtitle {
        font-size: 0.87rem;
        color: #475569;
        margin-bottom: 0.75rem;
    }
    .score-bar-wrap { margin-bottom: 0.6rem; }
    .score-bar-label {
        display: flex;
        justify-content: space-between;
        font-size: 0.84rem;
        color: #334155;
        margin-bottom: 0.2rem;
    }
    .score-bar-track {
        width: 100%;
        height: 9px;
        background: #e2e8f0;
        border-radius: 999px;
        overflow: hidden;
    }
    .score-bar-fill {
        height: 100%;
        border-radius: 999px;
    }
    .disclaimer-strip {
        background: #f8fafc;
        border-left: 3px solid #0f766e;
        padding: 0.55rem 0.85rem;
        border-radius: 0 8px 8px 0;
        font-size: 0.82rem;
        color: #475569;
        margin-top: 0.55rem;
    }
    div[data-testid="stTabs"] button[data-baseweb="tab"] {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 10px 10px 0 0;
        padding: 0.65rem 1.25rem;
        margin-right: 0.35rem;
        font-size: 0.92rem;
        font-weight: 600;
        color: #475569;
        transition: all 0.15s ease;
    }
    div[data-testid="stTabs"] button[data-baseweb="tab"]:hover {
        background: #f0fdf4;
        color: #166534;
        border-color: #86efac;
    }
    div[data-testid="stTabs"] button[data-baseweb="tab"][aria-selected="true"] {
        background: #1b6b46;
        color: #ffffff;
        border-color: #1b6b46;
        box-shadow: 0 2px 8px rgba(27, 107, 70, 0.22);
    }
    div[data-testid="stTabs"] div[data-baseweb="tab-highlight"] {
        background-color: transparent !important;
    }
    div[data-testid="stTabs"] div[data-baseweb="tab-list"] {
        gap: 0.25rem;
        border-bottom: 2px solid #cbd5e1;
        margin-bottom: 0.85rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# CACHED DATA LOADING & DYNAMIC MULTI-FARMER HELPERS
# ---------------------------------------------------------------------------


@st.cache_data
def load_scope_base_data(scope: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load base locations, bee flora, and monthly forage calendar for the active scope."""
    flora = forage.load_bee_flora()

    if scope == "chikmagaluru_local":
        locations = pd.read_csv(DATA_DIR / "chikmagaluru_multi_farmer_locations.csv")
        locations["location_id"] = locations["location_id"].astype(str).str.strip()
        locations["farmer_id"] = locations["farmer_id"].astype(str).str.strip()
        locations["agro_climatic_zone"] = locations["agro_climatic_zone"].astype(str).str.strip()
        calendar = pd.read_csv(DATA_DIR / "chikmagaluru_multi_farmer_forage.csv")
        calendar["location_id"] = calendar["location_id"].astype(str).str.strip()
        calendar["month"] = calendar["month"].astype(int)
        calendar["forage_score"] = calendar["forage_score"].astype(float)
        return locations, flora, calendar

    locations = pd.read_csv(DATA_DIR / "locations.csv")
    locations["location_id"] = locations["location_id"].astype(str).str.strip()
    locations["agro_climatic_zone"] = locations["agro_climatic_zone"].astype(str).str.strip()
    locations["farmer_id"] = "Farmer_A"
    locations["farmer_label"] = "Farmer A (Green)"
    locations["farmer_color"] = "green"
    locations["site_type"] = "Apiary Farm"
    locations["distance_from_home_km"] = 0.0

    raw_forage = forage.calculate_monthly_forage(bee_flora=flora, locations=locations)
    calendar = forage.normalize_forage_scores(raw_forage)
    return locations, flora, calendar


@st.cache_data
def load_base_distance_matrix(scope: str, mode: str) -> pd.DataFrame:
    """Load cached travel distance matrix for the base sites in the active scope."""
    if scope == "chikmagaluru_local":
        matrix_path = DATA_DIR / (
            "chikmagaluru_multi_farmer_travel_road.csv"
            if mode == "road"
            else "chikmagaluru_multi_farmer_travel_haversine.csv"
        )
        loc_path = DATA_DIR / "chikmagaluru_multi_farmer_locations.csv"
    else:
        matrix_path = DATA_DIR / (
            "travel_matrix_road.csv" if mode == "road" else "travel_matrix_haversine.csv"
        )
        loc_path = DATA_DIR / "locations.csv"

    if matrix_path.exists():
        matrix = pd.read_csv(matrix_path, index_col=0)
    elif mode == "haversine":
        locs = pd.read_csv(loc_path)
        matrix = distance_matrix.build_travel_matrix(locs, mode="haversine")
        distance_matrix.save_travel_matrix(matrix, output_path=matrix_path)
    else:
        raise FileNotFoundError(
            f"Cached road-distance matrix ({matrix_path.name}) not found. "
            "Switch to Haversine distance or generate the road matrix."
        )

    matrix.index = matrix.index.astype(str).str.strip()
    matrix.columns = matrix.columns.astype(str).str.strip()
    return matrix.apply(pd.to_numeric, errors="raise")


def infer_chikmagaluru_zone(longitude: float) -> str:
    """Assign an illustrative Chikkamagaluru agro-climatic zone based on west-to-east gradient."""
    if longitude < 75.76:
        return "9"  # Western Ghats Hilly Zone
    if longitude > 75.83:
        return "6"  # Eastern Southern Dry Zone edge
    return "7"      # Southern Transition Zone


def build_augmented_farmer_datasets(
    base_locations: pd.DataFrame,
    base_calendar: pd.DataFrame,
    base_matrix: pd.DataFrame,
    added_sites: list[dict[str, Any]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Merge user-created map spots into the live locations, forage calendar, and travel matrix."""
    if not added_sites:
        return base_locations, base_calendar, base_matrix

    added_loc_rows = []
    added_cal_rows = []
    for s in added_sites:
        added_loc_rows.append(
            {
                "farmer_id": s["farmer_id"],
                "farmer_label": s["farmer_label"],
                "farmer_color": s["farmer_color"],
                "location_id": s["location_id"],
                "name": s["name"],
                "latitude": float(s["latitude"]),
                "longitude": float(s["longitude"]),
                "climate_score": float(s["climate_score"]),
                "landcover_score": float(s["landcover_score"]),
                "accessibility_score": float(s["accessibility_score"]),
                "district": s["district"],
                "agro_climatic_zone": str(s["agro_climatic_zone"]),
                "site_type": s["site_type"],
                "distance_from_home_km": float(s["distance_from_home_km"]),
                "notes": s["notes"],
            }
        )
        profile = ZONE_FORAGE_PROFILES.get(str(s["agro_climatic_zone"]), ZONE_FORAGE_PROFILES["7"])
        for m_idx, score in enumerate(profile, start=1):
            added_cal_rows.append(
                {"location_id": s["location_id"], "month": m_idx, "forage_score": float(score)}
            )

    all_locs = pd.concat([base_locations, pd.DataFrame(added_loc_rows)], ignore_index=True)
    all_cal = pd.concat([base_calendar, pd.DataFrame(added_cal_rows)], ignore_index=True)

    # Expand travel matrix cleanly: keep cached OSRM/Haversine for existing pairs,
    # compute exact Haversine for any newly added dynamic spots (no live API latency)
    all_ids = all_locs["location_id"].tolist()
    haversine_full = distance_matrix.build_travel_matrix(all_locs, mode="haversine")
    combined_matrix = haversine_full.loc[all_ids, all_ids].copy()

    existing_ids = [lid for lid in base_matrix.index if lid in all_ids]
    combined_matrix.loc[existing_ids, existing_ids] = base_matrix.loc[existing_ids, existing_ids]

    return all_locs, all_cal, combined_matrix


def forage_condition_badge(score: float) -> tuple[str, str]:
    if score >= 0.75:
        return "High", "badge-high"
    if score >= 0.50:
        return "Moderate", "badge-medium"
    if score >= 0.25:
        return "Low", "badge-low"
    return "Very Low", "badge-low"


def suitability_badge_class(level: str) -> str:
    return {"High": "badge-high", "Medium": "badge-medium", "Low": "badge-low"}.get(
        level, "badge-neutral"
    )


def farmer_badge_class(color_key: str) -> str:
    return {"green": "badge-high", "blue": "badge-blue", "red": "badge-red"}.get(
        color_key, "badge-neutral"
    )


def score_bar_html(label: str, value: float, weight: float, color: str) -> str:
    pct = max(0.0, min(100.0, float(value) * 100.0))
    return (
        "<div class='score-bar-wrap'>"
        f"<div class='score-bar-label'><span>{label} <span style='color:#94a3b8'>(w={weight:.2f})</span></span>"
        f"<strong>{value:.3f}</strong></div>"
        "<div class='score-bar-track'>"
        f"<div class='score-bar-fill' style='width:{pct:.1f}%;background:{color}'></div>"
        "</div></div>"
    )


def get_active_flora_for_site_month(
    flora_df: pd.DataFrame,
    agro_climatic_zone: str,
    month: int,
) -> pd.DataFrame:
    """Return flora records from bee_flora.csv documented/estimated for this zone and month."""
    zone_str = str(agro_climatic_zone).strip()
    contributions = forage.calculate_plant_contributions(flora_df)
    month_contrib = contributions.loc[contributions["month"] == month].set_index("plant_id")[
        "contribution"
    ]

    matched_rows: list[dict[str, Any]] = []
    for record in flora_df.itertuples(index=False):
        zones = forage.parse_zone_list(record.agro_climatic_zones)
        months = forage.parse_month_list(record.flowering_months)
        if zone_str in zones and month in months:
            matched_rows.append(
                {
                    "Common Name": record.common_name,
                    "Scientific Name": record.scientific_name,
                    "Category": record.plant_category,
                    "Nectar": float(record.nectar_availability),
                    "Pollen": float(record.pollen_availability),
                    "Confidence": record.data_confidence,
                    "Contribution": float(month_contrib.get(record.plant_id, 0.0)),
                    "Source": record.source,
                }
            )

    if not matched_rows:
        return pd.DataFrame(
            columns=[
                "Common Name", "Scientific Name", "Category",
                "Nectar", "Pollen", "Confidence", "Contribution", "Source",
            ]
        )
    return pd.DataFrame(matched_rows).sort_values("Contribution", ascending=False).reset_index(drop=True)


def build_selected_month_forage_chart(
    calendar: pd.DataFrame,
    location_id: str,
    locations: pd.DataFrame,
    selected_month: int,
) -> go.Figure:
    fig = forage_view.create_forage_trend_chart(calendar, location_id, locations=locations)
    selected_label = MONTH_SHORT[selected_month - 1]
    month_row = calendar.loc[
        (calendar["location_id"] == location_id) & (calendar["month"] == selected_month),
        "forage_score",
    ]
    selected_score = float(month_row.iloc[0]) if not month_row.empty else 0.0

    fig.add_vline(x=selected_label, line_width=2, line_dash="dash", line_color="#d97706")
    fig.add_trace(
        go.Scatter(
            x=[selected_label],
            y=[selected_score],
            mode="markers+text",
            marker=dict(size=13, color="#d97706", line=dict(width=2, color="#ffffff")),
            text=[f"{selected_label}: {selected_score:.2f}"],
            textposition="top center",
            textfont=dict(size=11, color="#92400e"),
            hovertemplate=f"<b>Selected: {MONTH_NAMES[selected_month - 1]}</b><br>Forage score: {selected_score:.3f}<extra></extra>",
            showlegend=False,
        )
    )
    fig.update_layout(height=295, margin=dict(l=10, r=10, t=48, b=32), paper_bgcolor="#ffffff")
    return fig


def build_migration_timeline_chart(
    schedule_df: pd.DataFrame,
    locations: pd.DataFrame,
    selected_month: int,
    title: str,
) -> go.Figure:
    name_map = dict(zip(locations["location_id"], locations["name"]))
    fig = go.Figure()

    for _, row in schedule_df.iterrows():
        m = int(row["month"])
        loc_id = str(row["location_id"])
        prev_loc = row["previous_location"]
        is_move = prev_loc is not None and pd.notna(prev_loc) and str(prev_loc) != loc_id
        dist = float(row["travel_distance"])
        color = SITE_COLORS.get(loc_id, "#0f766e")
        border_color = "#0f172a" if m == selected_month else ("#d97706" if is_move else "#ffffff")
        border_width = 3 if m == selected_month else (2.5 if is_move else 1)

        action_label = (
            f"Move from {prev_loc} ({dist:.1f} km)"
            if is_move
            else ("Start" if prev_loc is None or pd.isna(prev_loc) else "Stay")
        )
        short_id = loc_id.replace("FA_", "").replace("FB_", "").replace("FC_", "")
        fig.add_trace(
            go.Bar(
                x=[MONTH_SHORT[m - 1]],
                y=[1],
                marker=dict(color=color, line=dict(color=border_color, width=border_width)),
                text=f"{short_id}<br>{'Move' if is_move else ('Stay' if m > 1 else 'Start')}",
                textposition="inside",
                insidetextanchor="middle",
                textangle=0,
                textfont=dict(color="#ffffff", size=11),
                hovertemplate=(
                    f"<b>{MONTH_NAMES[m - 1]}</b><br>"
                    f"Site: {name_map.get(loc_id, loc_id)}<br>"
                    f"Action: {action_label}<br>"
                    f"Forage: {float(row['forage_score']):.3f} | Reward: {float(row['monthly_reward']):.3f}<br>"
                    f"Cumulative Score: {float(row['cumulative_score']):.3f}"
                    "<extra></extra>"
                ),
                showlegend=False,
            )
        )

    fig.update_layout(
        title=dict(text=title, x=0.01, xanchor="left", font=dict(size=14)),
        barmode="stack",
        height=180,
        margin=dict(l=10, r=10, t=42, b=28),
        yaxis=dict(visible=False, range=[0, 1.15]),
        xaxis=dict(title=None, tickmode="array", tickvals=MONTH_SHORT),
        template="plotly_white",
        paper_bgcolor="#ffffff",
    )
    return fig


def format_schedule_display(schedule_df: pd.DataFrame, locations: pd.DataFrame) -> pd.DataFrame:
    name_map = dict(zip(locations["location_id"], locations["name"]))
    type_map = (
        dict(zip(locations["location_id"], locations["site_type"]))
        if "site_type" in locations.columns
        else {}
    )
    rows: list[dict[str, Any]] = []
    for _, r in schedule_df.iterrows():
        m = int(r["month"])
        loc_id = str(r["location_id"])
        prev_loc = r["previous_location"]
        has_prev = prev_loc is not None and pd.notna(prev_loc)
        dist = float(r["travel_distance"])

        if not has_prev:
            action = "Start (free choice)"
        elif str(prev_loc) == loc_id:
            action = "Stay"
        else:
            action = f"Move: {prev_loc} → {loc_id}"

        rows.append(
            {
                "Month": MONTH_NAMES[m - 1],
                "Location": name_map.get(loc_id, loc_id),
                "Site Type": type_map.get(loc_id, "Apiary Farm"),
                "Action": action,
                "Distance (km)": round(dist, 2),
                "Forage": round(float(r["forage_score"]), 3),
                "Reward": round(float(r["monthly_reward"]), 3),
                "Transition Cost": round(float(r["transition_cost"]), 3),
                "Cumulative Score": round(float(r["cumulative_score"]), 3),
            }
        )
    return pd.DataFrame(rows)


def extract_metric_row(comparison_df: pd.DataFrame, algo_label: str) -> pd.Series:
    return comparison_df.loc[comparison_df["algorithm"] == algo_label].iloc[0]


# ---------------------------------------------------------------------------
# SESSION STATE INITIALIZATION & SCOPE / FARMER SWITCHING
# ---------------------------------------------------------------------------

if "study_scope_label" not in st.session_state:
    st.session_state["study_scope_label"] = "Chikkamagaluru Multi-Farmer Local (3 Farmers)"
if "active_scope_loaded" not in st.session_state:
    st.session_state["active_scope_loaded"] = None
if "active_farmer_id" not in st.session_state:
    st.session_state["active_farmer_id"] = "Farmer_A"
if "active_farmer_loaded" not in st.session_state:
    st.session_state["active_farmer_loaded"] = None
if "added_farmer_sites" not in st.session_state:
    st.session_state["added_farmer_sites"] = []
if "create_spot_mode" not in st.session_state:
    st.session_state["create_spot_mode"] = False
if "create_spot_type" not in st.session_state:
    st.session_state["create_spot_type"] = "Relocatable Spot"
if "create_spot_farmer" not in st.session_state:
    st.session_state["create_spot_farmer"] = "Farmer B (Blue)"
if "last_map_click_signature" not in st.session_state:
    st.session_state["last_map_click_signature"] = None
if "last_pin_click_signature" not in st.session_state:
    st.session_state["last_pin_click_signature"] = None
if "selected_month" not in st.session_state:
    st.session_state["selected_month"] = 8
if "relocation_activated" not in st.session_state:
    st.session_state["relocation_activated"] = False
if "map_mode_label" not in st.session_state:
    st.session_state["map_mode_label"] = "Farmer Pins & Site Types"
if "apply_scenario_to_map" not in st.session_state:
    st.session_state["apply_scenario_to_map"] = True

# Sidebar scope selector
st.sidebar.markdown("## 🗺️ Planning Scope & Controls")
scope_label = st.sidebar.radio(
    "Study Area Mode",
    options=list(STUDY_SCOPES.keys()),
    key="study_scope_label",
)
active_scope = STUDY_SCOPES[scope_label]
is_local_mode = active_scope == "chikmagaluru_local"

distance_choice = st.sidebar.selectbox(
    "Travel distance model",
    ["Road network distance (cached OSRM)", "Haversine straight-line distance"],
    index=0,
    key="distance_model_select",
)
distance_mode = "road" if distance_choice.startswith("Road") else "haversine"

basemap_choice = st.sidebar.selectbox(
    "GIS basemap tiles",
    ["OpenStreetMap", "OpenTopoMap"],
    index=0,
    key="basemap_select",
)

# Load base datasets and travel matrix
try:
    base_locations, flora, base_calendar = load_scope_base_data(active_scope)
except Exception as exc:
    st.error(f"Unable to load project datasets: {exc}")
    st.stop()

try:
    base_travel_matrix = load_base_distance_matrix(active_scope, distance_mode)
    distance_label = (
        "Cached OSRM road-network estimates"
        if distance_mode == "road"
        else "Haversine straight-line distances"
    )
except Exception as err:
    if distance_mode == "road":
        st.sidebar.warning(f"Road matrix unavailable ({err}). Falling back to Haversine.")
        distance_mode = "haversine"
        base_travel_matrix = load_base_distance_matrix(active_scope, "haversine")
        distance_label = "Haversine straight-line distances (fallback)"
    else:
        st.error(f"Unable to load travel matrix: {err}")
        st.stop()

# Merge user-added farmer spots directly into the live datasets (only for the active scope)
scope_added_sites = [s for s in st.session_state["added_farmer_sites"] if s["scope"] == active_scope]
all_locations, all_calendar, full_travel_matrix = build_augmented_farmer_datasets(
    base_locations, base_calendar, base_travel_matrix, scope_added_sites
)

# Apply queued programmatic state transitions BEFORE widgets render
if st.session_state.get("pending_active_farmer_id") in FARMERS:
    st.session_state["active_farmer_id"] = st.session_state.pop("pending_active_farmer_id")
if st.session_state.get("pending_map_mode_label") in MAP_MODES:
    st.session_state["map_mode_label"] = st.session_state.pop("pending_map_mode_label")

active_farmer_id = st.session_state["active_farmer_id"] if is_local_mode else "Farmer_A"
active_farmer_meta = FARMERS[active_farmer_id]

# Filter active farmer's sites vs. neighboring farmers' sites
if is_local_mode:
    locations = all_locations.loc[all_locations["farmer_id"] == active_farmer_id].reset_index(drop=True)
    other_farmers_df = all_locations.loc[all_locations["farmer_id"] != active_farmer_id].reset_index(drop=True)
else:
    locations = all_locations.reset_index(drop=True)
    other_farmers_df = pd.DataFrame()

location_ids = locations["location_id"].tolist()
location_name_map = dict(zip(locations["location_id"], locations["name"]))
location_district_map = dict(zip(locations["location_id"], locations["district"]))
location_type_map = dict(zip(locations["location_id"], locations["site_type"]))
home_site_id = location_ids[0] if is_local_mode else None

calendar = all_calendar.loc[all_calendar["location_id"].isin(location_ids)].reset_index(drop=True)
travel_matrix = full_travel_matrix.loc[location_ids, location_ids].copy()

# Reset selections cleanly when switching scope or active farmer
scope_changed = st.session_state["active_scope_loaded"] != active_scope
farmer_changed = st.session_state["active_farmer_loaded"] != active_farmer_id

if scope_changed or farmer_changed:
    st.session_state["active_scope_loaded"] = active_scope
    st.session_state["active_farmer_loaded"] = active_farmer_id
    st.session_state["selected_location_id"] = location_ids[0]
    st.session_state["scenario_initial_location"] = (
        location_ids[0] if is_local_mode else "Baseline (No Fixed Start)"
    )
    if scope_changed:
        st.session_state["relocation_activated"] = False
        st.session_state["map_mode_label"] = (
            "Farmer Pins & Site Types" if is_local_mode else "Location Suitability"
        )
        st.session_state["selected_month"] = 8 if is_local_mode else 3
    st.session_state["last_map_click_signature"] = None
    st.session_state["last_pin_click_signature"] = None

if st.session_state.get("pending_selected_location_id") in location_ids:
    st.session_state["selected_location_id"] = st.session_state.pop("pending_selected_location_id")
if st.session_state.get("pending_scenario_location") is not None:
    st.session_state["scenario_initial_location"] = st.session_state.pop("pending_scenario_location")

if st.session_state.get("selected_location_id") not in location_ids:
    st.session_state["selected_location_id"] = location_ids[0]
if st.session_state.get("scenario_initial_location") not in (["Baseline (No Fixed Start)"] + location_ids):
    st.session_state["scenario_initial_location"] = location_ids[0] if is_local_mode else "Baseline (No Fixed Start)"


# ---------------------------------------------------------------------------
# REMAINING SIDEBAR CONTROLS
# ---------------------------------------------------------------------------

st.sidebar.markdown("### 🐝 Illustrative Foraging Radius")
show_foraging_radius = st.sidebar.checkbox(
    "Show foraging radius on map",
    value=True,
    help="Illustrative configurable overlay (default 3.0 km) inspired by Kotovs & Zacepins (2023).",
)
foraging_radius_km = st.sidebar.slider(
    "Radius around selected site (km)",
    min_value=1.0,
    max_value=10.0,
    value=3.0,
    step=0.5,
    disabled=not show_foraging_radius,
)
st.sidebar.caption("Illustrative configurable radius, not field-measured.")

st.sidebar.markdown("### ⚙️ Optimizer Weights")
alpha = st.sidebar.slider("Forage importance (α)", 0.0, 1.0, 0.60, 0.05)
beta = round(1.0 - alpha, 2)
st.sidebar.caption(f"Suitability importance (β = 1 − α): **{beta:.2f}**")

lambda_distance = st.sidebar.slider("Travel distance penalty (λ_dist)", 0.0, 1.0, 0.20, 0.05)
lambda_migration = st.sidebar.slider("Migration penalty (λ_mig)", 0.0, 1.0, 0.10, 0.05)

with st.sidebar.expander("Suitability WLC Weights", expanded=False):
    st.caption("Normalized to sum to 1.0 before calling `suitability.calculate_suitability()`.")
    w_climate_raw = st.slider("Climate weight", 0.0, 1.0, 1.0, 0.05, key="w_climate_raw")
    w_land_raw = st.slider("Land-cover weight", 0.0, 1.0, 1.0, 0.05, key="w_land_raw")
    w_access_raw = st.slider("Accessibility weight", 0.0, 1.0, 1.0, 0.05, key="w_access_raw")
    w_total = w_climate_raw + w_land_raw + w_access_raw
    if w_total <= 0:
        wlc_weights = suitability_module.DEFAULT_WEIGHTS.copy()
        st.warning("All weights zero; reverting to equal weights (1/3 each).")
    else:
        wlc_weights = {
            "climate": w_climate_raw / w_total,
            "landcover": w_land_raw / w_total,
            "accessibility": w_access_raw / w_total,
        }
    st.caption(
        f"Normalized: Climate **{wlc_weights['climate']:.2f}** · "
        f"Land-cover **{wlc_weights['landcover']:.2f}** · "
        f"Access **{wlc_weights['accessibility']:.2f}**"
    )

# Run Suitability + DP vs. Greedy Evaluation for the active farmer!
suitability_df = suitability_module.calculate_suitability(locations, weights=wlc_weights)
default_baseline_start = home_site_id if is_local_mode else None

try:
    baseline_comparison_df, baseline_schedules = evaluation.compare_algorithms(
        suitability_df=suitability_df,
        flowering_df=calendar,
        travel_matrix_df=travel_matrix,
        alpha=alpha,
        beta=beta,
        lambda_distance=lambda_distance,
        lambda_migration=lambda_migration,
        initial_location=default_baseline_start,
        require_complete_year=True,
    )
except Exception as exc:
    st.error(f"Algorithm evaluation failed: {exc}")
    st.stop()

scenario_option = st.session_state["scenario_initial_location"]
scenario_initial_loc = None if scenario_option == "Baseline (No Fixed Start)" else scenario_option

if scenario_initial_loc != default_baseline_start:
    scenario_comparison_df, scenario_schedules = evaluation.compare_algorithms(
        suitability_df=suitability_df,
        flowering_df=calendar,
        travel_matrix_df=travel_matrix,
        alpha=alpha,
        beta=beta,
        lambda_distance=lambda_distance,
        lambda_migration=lambda_migration,
        initial_location=scenario_initial_loc,
        require_complete_year=True,
    )
else:
    scenario_comparison_df = baseline_comparison_df
    scenario_schedules = baseline_schedules

use_scenario_active = (
    scenario_initial_loc != default_baseline_start and st.session_state["apply_scenario_to_map"]
)
active_comparison_df = scenario_comparison_df if use_scenario_active else baseline_comparison_df
active_schedules = scenario_schedules if use_scenario_active else baseline_schedules
active_initial_loc = scenario_initial_loc if use_scenario_active else default_baseline_start

active_dp_schedule = active_schedules["dynamic_programming"]
active_greedy_schedule = active_schedules["greedy"]
active_dp_metrics = extract_metric_row(active_comparison_df, "Dynamic Programming (DP)")
active_greedy_metrics = extract_metric_row(active_comparison_df, "Greedy Baseline")

selected_loc_id = st.session_state["selected_location_id"]
selected_month = int(st.session_state["selected_month"])


# ---------------------------------------------------------------------------
# HERO HEADER & OVERVIEW KPI STRIP
# ---------------------------------------------------------------------------

subtitle_text = (
    f"Active: {active_farmer_meta['label']} ({len(locations)} sites) — Full Multi-Farmer Suitability, Forage, What-If & DP vs. Greedy Planning"
    if is_local_mode
    else "Karnataka Multi-District Overview — Multi-Criteria Suitability, Seasonal Bee Forage & DP Migration Planning"
)
scope_pill = active_farmer_meta["pill"] if is_local_mode else "🗺️ Karnataka Multi-District"

st.markdown(
    f"""
    <div class="gis-header">
        <div>
            <h1>🐝 Apiculture Location &amp; Seasonal Planning</h1>
            <p>{subtitle_text}</p>
        </div>
        <div class="gis-header-pill">{scope_pill}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

sel_forage_val = float(
    calendar.loc[
        (calendar["location_id"] == selected_loc_id) & (calendar["month"] == selected_month),
        "forage_score",
    ].iloc[0]
)
dp_vs_greedy_delta = float(active_dp_metrics["total_objective_score"]) - float(
    active_greedy_metrics["total_objective_score"]
)

k1, k2, k3, k4 = st.columns(4)
k1.metric(
    "Selected Site",
    f"{selected_loc_id} ({location_type_map[selected_loc_id]})",
    help="Click any marker on the GIS map to inspect it (clicking another farmer's pin switches to that farmer!).",
)
k2.metric(
    f"{MONTH_SHORT[selected_month - 1]} Forage ({selected_loc_id})",
    f"{sel_forage_val:.3f}",
    delta=forage_condition_badge(sel_forage_val)[0],
    delta_color="off",
)
k3.metric(
    f"DP Score ({active_farmer_id.replace('_', ' ')})",
    f"{float(active_dp_metrics['total_objective_score']):.3f}",
    delta=f"{dp_vs_greedy_delta:+.3f} vs Greedy",
)
k4.metric(
    "DP Moves",
    f"{int(active_dp_metrics['num_migrations'])} move(s)",
    delta=f"{float(active_dp_metrics['total_travel_distance_km']):.1f} km ({distance_mode})",
    delta_color="off",
)


# ---------------------------------------------------------------------------
# FIXED TOP SECTION: INTERACTIVE MULTI-FARMER GIS MAP + TOOLBAR
# ---------------------------------------------------------------------------

with st.container(border=True):
    st.markdown(
        "<div style='display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;margin-bottom:0.35rem;'>"
        "<div class='section-title'>Interactive Multi-Farmer GIS Apiary Map</div>"
        "<div style='font-size:0.82rem;color:#64748b;'>Switch between Farmer A, B, or C — or click any pin on the map to inspect &amp; optimize that farmer</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    # Row 1: Active Farmer switcher (in local mode) + Map Visualization Layer pill bar
    if is_local_mode:
        f_col, l_col = st.columns([1.65, 3.0], gap="medium")
        with f_col:
            st.segmented_control(
                "Active Farmer",
                options=list(FARMERS.keys()),
                format_func=lambda fid: FARMERS[fid]["pill"],
                selection_mode="single",
                required=True,
                width="stretch",
                key="active_farmer_id",
            )
        with l_col:
            st.segmented_control(
                "Map Visualization Layer",
                options=list(MAP_MODES.keys()),
                format_func=lambda k: MAP_MODE_DISPLAY[k],
                selection_mode="single",
                required=True,
                width="stretch",
                key="map_mode_label",
            )
    else:
        st.segmented_control(
            "Map Visualization Layer",
            options=list(MAP_MODES.keys()),
            format_func=lambda k: MAP_MODE_DISPLAY[k],
            selection_mode="single",
            required=True,
            width="stretch",
            key="map_mode_label",
        )

    # Row 2: Spacious Month Slider, Selected Site, Activate Relocation Button, and Create Spot Toggle
    tb_month, tb_site, tb_reloc, tb_add = st.columns([2.1, 1.7, 1.45, 1.35], gap="medium")
    with tb_month:
        st.select_slider(
            "Active Month (Seasonal Exploration)",
            options=list(range(1, 13)),
            format_func=lambda m: MONTH_NAMES[m - 1],
            key="selected_month",
        )
    with tb_site:
        st.selectbox(
            "Selected Candidate Site",
            options=location_ids,
            format_func=lambda lid: location_name_map[lid],
            key="selected_location_id",
        )
    with tb_reloc:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        if not st.session_state["relocation_activated"]:
            if st.button(
                "🚀 Activate Relocation Plan",
                type="primary",
                width="stretch",
                key="activate_relocation_btn",
                help="Run and draw the migration path arrows on the map based on the current parameters.",
            ):
                st.session_state["relocation_activated"] = True
                st.session_state["pending_map_mode_label"] = "Optimized Migration Route (DP)"
                st.rerun()
        else:
            if st.button(
                "✖ Hide Relocation Paths",
                width="stretch",
                key="hide_relocation_btn",
                help="Hide path arrows and return to showing locations only.",
            ):
                st.session_state["relocation_activated"] = False
                st.session_state["pending_map_mode_label"] = (
                    "Farmer Pins & Site Types" if is_local_mode else "Location Suitability"
                )
                st.rerun()
    with tb_add:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        st.toggle(
            "➕ Create Spot",
            key="create_spot_mode",
            help="Turn ON, choose Spot Type & Farmer (A, B, C), then click anywhere on the map to add a live spot for that farmer!",
        )

    # Compact instant-placement bar when Create mode is ON
    if st.session_state["create_spot_mode"]:
        st.markdown("<hr style='margin:0.55rem 0 0.65rem 0;border:none;border-top:1px solid #e2e8f0;'/>", unsafe_allow_html=True)
        p1, p2, p3, p4 = st.columns([1.8, 1.9, 0.9, 1.0], gap="medium")
        with p1:
            st.radio(
                "Create Apiary or Relocation Location",
                options=["Apiary Farm", "Relocatable Spot"],
                horizontal=True,
                key="create_spot_type",
            )
        with p2:
            st.radio(
                "Choose Farmer (A, B, C)",
                options=[m["label"] for m in FARMERS.values()],
                horizontal=True,
                key="create_spot_farmer",
            )
        with p3:
            st.markdown("<div style='height:22px'></div>", unsafe_allow_html=True)
            if st.button("Undo Added", width="stretch", disabled=len(scope_added_sites) == 0):
                for idx in range(len(st.session_state["added_farmer_sites"]) - 1, -1, -1):
                    if st.session_state["added_farmer_sites"][idx]["scope"] == active_scope:
                        st.session_state["added_farmer_sites"].pop(idx)
                        break
                st.rerun()
        with p4:
            st.markdown("<div style='height:22px'></div>", unsafe_allow_html=True)
            if st.button("Reset Added", width="stretch", disabled=len(scope_added_sites) == 0):
                st.session_state["added_farmer_sites"] = [
                    s for s in st.session_state["added_farmer_sites"] if s["scope"] != active_scope
                ]
                st.rerun()

        st.info(
            f"**Click anywhere on the map below** to immediately add a live **{st.session_state['create_spot_type']}** "
            f"for **{st.session_state['create_spot_farmer']}** — it will appear on the map and automatically join that "
            "farmer's suitability, forage, DP, and Greedy optimization!"
        )

selected_loc_id = st.session_state["selected_location_id"]
selected_month = int(st.session_state["selected_month"])
map_mode_label = st.session_state["map_mode_label"] or "Optimized Migration Route (DP)"
map_mode = MAP_MODES[map_mode_label]

# Configure map layers cleanly
if map_mode == "suitability":
    map_color_by = "suitability"
    map_schedule = None
    map_show_route = False
    map_route_name = f"{active_farmer_meta['label']} — DP Route"
    map_route_color = map_view.ROUTE_COLOR
elif map_mode == "forage":
    map_color_by = "forage"
    map_schedule = None
    map_show_route = False
    map_route_name = f"{active_farmer_meta['label']} — DP Route"
    map_route_color = map_view.ROUTE_COLOR
elif map_mode == "farmer":
    map_color_by = "farmer"
    map_schedule = None
    map_show_route = False
    map_route_name = f"{active_farmer_meta['label']} — DP Route"
    map_route_color = map_view.ROUTE_COLOR
elif map_mode == "dp_route":
    map_color_by = "farmer" if is_local_mode else "suitability"
    map_show_route = bool(st.session_state["relocation_activated"])
    map_schedule = active_dp_schedule if map_show_route else None
    map_route_name = f"{active_farmer_meta['label']} — DP Route"
    map_route_color = active_farmer_meta["hex"] if is_local_mode else map_view.ROUTE_COLOR
else:  # greedy_route
    map_color_by = "farmer" if is_local_mode else "suitability"
    map_show_route = bool(st.session_state["relocation_activated"])
    map_schedule = active_greedy_schedule if map_show_route else None
    map_route_name = f"{active_farmer_meta['label']} — Greedy Route"
    map_route_color = map_view.COMPARE_COLOR

# Build neighboring farmers' pins so ALL 3 farmers remain visible and clickable on the map
neighbor_pins: list[dict[str, Any]] = []
if is_local_mode and not other_farmers_df.empty:
    for row in other_farmers_df.itertuples(index=False):
        neighbor_pins.append(
            {
                "spot_id": row.location_id,
                "name": row.location_id,
                "site_type": row.site_type,
                "farmer_color": row.farmer_color,
                "farmer_label": row.farmer_label,
                "latitude": float(row.latitude),
                "longitude": float(row.longitude),
                "distance_from_home_km": float(row.distance_from_home_km),
            }
        )

map_state = map_view.render_map(
    locations=locations,
    suitability=suitability_df,
    schedule=map_schedule,
    compare_schedule=None,
    forage=calendar,
    month=selected_month,
    show_route=map_show_route,
    color_by=map_color_by,
    tiles=basemap_choice,
    selected_location=selected_loc_id,
    foraging_radius_km=foraging_radius_km if show_foraging_radius else None,
    initial_location=active_initial_loc,
    route_name=map_route_name,
    route_color=map_route_color,
    custom_spots=neighbor_pins,
    local_radius_km=15.0 if is_local_mode else None,
    home_location=home_site_id,
    show_legend=False,  # Clean presentation map without bottom-right legend box
    height=520,
    key=f"primary_gis_map_{active_scope}_{active_farmer_id}",
)

# Handle map clicks: instant live spot creation (Create mode ON) OR click-to-select site/farmer (Create mode OFF)
if isinstance(map_state, dict):
    raw_tooltip = map_state.get("last_object_clicked_tooltip")
    raw_obj_coords = map_state.get("last_object_clicked")
    raw_empty_click = map_state.get("last_clicked")

    if st.session_state["create_spot_mode"]:
        click_pt = raw_empty_click if (
            isinstance(raw_empty_click, dict)
            and raw_empty_click.get("lat") is not None
            and raw_empty_click.get("lng") is not None
        ) else raw_obj_coords

        if (
            isinstance(click_pt, dict)
            and click_pt.get("lat") is not None
            and click_pt.get("lng") is not None
        ):
            pin_sig = (round(float(click_pt["lat"]), 5), round(float(click_pt["lng"]), 5))
            if pin_sig != st.session_state["last_pin_click_signature"]:
                st.session_state["last_pin_click_signature"] = pin_sig
                chosen_farmer_label = st.session_state["create_spot_farmer"]
                chosen_fid = FARMER_LABEL_TO_ID[chosen_farmer_label]
                f_meta = FARMERS[chosen_fid]
                chosen_type = st.session_state["create_spot_type"]

                # Count existing sites for that farmer to generate clean ID & name
                existing_for_farmer = all_locations.loc[all_locations["farmer_id"] == chosen_fid]
                next_idx = len(existing_for_farmer) + 1
                new_loc_id = f"{f_meta['prefix']}_USR_{next_idx:02d}"
                home_ref = existing_for_farmer.iloc[0] if not existing_for_farmer.empty else locations.iloc[0]
                dist_home = distance_matrix.haversine_distance(
                    float(home_ref["latitude"]), float(home_ref["longitude"]), pin_sig[0], pin_sig[1]
                )
                zone_inferred = infer_chikmagaluru_zone(pin_sig[1])

                st.session_state["added_farmer_sites"].append(
                    {
                        "scope": active_scope,
                        "farmer_id": chosen_fid,
                        "farmer_label": f_meta["label"],
                        "farmer_color": f_meta["color"],
                        "location_id": new_loc_id,
                        "name": f"{chosen_fid} - {new_loc_id} ({chosen_type} — {dist_home:.1f} km)",
                        "latitude": pin_sig[0],
                        "longitude": pin_sig[1],
                        "climate_score": 0.79,
                        "landcover_score": 0.80,
                        "accessibility_score": 0.78,
                        "district": "Chikkamagaluru" if is_local_mode else "Karnataka",
                        "agro_climatic_zone": zone_inferred,
                        "site_type": chosen_type,
                        "distance_from_home_km": round(dist_home, 2),
                        "notes": (
                            f"User-placed {chosen_type.lower()} for {f_meta['label']} ({dist_home:.1f} km from home). "
                            f"Assigned Zone {zone_inferred} forage profile and integrated into live DP & Greedy optimization."
                        ),
                    }
                )
                # Automatically switch active farmer & selection to the newly placed live spot!
                if is_local_mode:
                    st.session_state["pending_active_farmer_id"] = chosen_fid
                st.session_state["pending_selected_location_id"] = new_loc_id
                st.rerun()
    else:
        if (
            isinstance(raw_empty_click, dict)
            and raw_empty_click.get("lat") is not None
            and raw_empty_click.get("lng") is not None
        ):
            st.session_state["last_pin_click_signature"] = (
                round(float(raw_empty_click["lat"]), 5),
                round(float(raw_empty_click["lng"]), 5),
            )
        click_sig = (
            raw_tooltip,
            (round(float(raw_obj_coords["lat"]), 5), round(float(raw_obj_coords["lng"]), 5))
            if isinstance(raw_obj_coords, dict)
            and raw_obj_coords.get("lat") is not None
            and raw_obj_coords.get("lng") is not None
            else None,
        )
        if (raw_tooltip is not None or raw_obj_coords is not None) and click_sig != st.session_state["last_map_click_signature"]:
            st.session_state["last_map_click_signature"] = click_sig
            # Resolve against ALL farmers' sites so clicking a Blue or Red pin switches farmers seamlessly!
            clicked_any = map_view.extract_clicked_location(map_state, all_locations)
            if clicked_any:
                owner_row = all_locations.loc[all_locations["location_id"] == clicked_any].iloc[0]
                owner_farmer = str(owner_row["farmer_id"])
                if is_local_mode and owner_farmer != active_farmer_id:
                    st.session_state["pending_active_farmer_id"] = owner_farmer
                    st.session_state["pending_selected_location_id"] = clicked_any
                    st.rerun()
                elif clicked_any != st.session_state["selected_location_id"]:
                    st.session_state["pending_selected_location_id"] = clicked_any
                    st.rerun()

radius_caption = (
    f" | Amber dashed ring: {foraging_radius_km:.1f} km foraging radius (illustrative)."
    if show_foraging_radius
    else ""
)
st.caption(
    f"Active: **{active_farmer_meta['pill']}** ({len(locations)} sites) | Layer: **{MAP_MODE_DISPLAY[map_mode_label]}** | "
    f"Month: **{MONTH_NAMES[selected_month - 1]}** | Distance: **{distance_label}** | "
    f"🏠 Apiary Farm · 🚩 Relocatable Spot{radius_caption}"
)


# ---------------------------------------------------------------------------
# FOUR FEATURE TABS DIRECTLY BELOW THE FIXED INTERACTIVE MAP
# ---------------------------------------------------------------------------

tab_profile, tab_whatif, tab_migration, tab_comparison = st.tabs(
    [
        "📍 Site Profile & Forage",
        "🧪 What-If Scenario Planning",
        "🗺️ Seasonal Migration Plan",
        "⚖️ DP vs. Greedy Comparison",
    ]
)

sel_loc_row = locations.loc[locations["location_id"] == selected_loc_id].iloc[0]
sel_suit_row = suitability_df.loc[suitability_df["location_id"] == selected_loc_id].iloc[0]
sel_suit_score = float(sel_suit_row["suitability_score"])
sel_suit_level = map_view.suitability_level(sel_suit_score)
sel_zone = str(sel_loc_row["agro_climatic_zone"])
sel_site_type = str(sel_loc_row["site_type"])
sel_forage_cond, sel_forage_cls = forage_condition_badge(sel_forage_val)
sel_extremes = forage_view.get_location_extremes(calendar, selected_loc_id)
active_flora_df = get_active_flora_for_site_month(flora, sel_zone, selected_month)
plan_context_label = (
    f"{active_farmer_meta['label']} · Start: {active_initial_loc}"
    if active_initial_loc
    else f"{active_farmer_meta['label']} · Free Month-1 Choice"
)


# ---------------------------------------------------------------------------
# TAB 1: SELECTED SITE PROFILE & SEASONAL FORAGE
# ---------------------------------------------------------------------------

with tab_profile:
    dist_home_line = ""
    if is_local_mode and home_site_id is not None:
        dist_home_val = float(sel_loc_row["distance_from_home_km"])
        road_from_home = float(travel_matrix.loc[home_site_id, selected_loc_id])
        dist_home_line = (
            f"<strong>Distance from Home ({home_site_id}):</strong> {dist_home_val:.1f} km straight-line "
            f"({road_from_home:.2f} km {distance_mode})<br/>"
        )

    site_type_badge_cls = "badge-high" if "Apiary" in sel_site_type else "badge-blue"

    st.markdown(
        f"<div class='section-title'>Selected Site Profile — {sel_loc_row['name']}</div>"
        f"<div class='section-subtitle'>Live site intelligence for <strong>{active_farmer_meta['label']}</strong> in <strong>{MONTH_NAMES[selected_month - 1]}</strong>.</div>",
        unsafe_allow_html=True,
    )

    info_c1, info_c2, info_c3 = st.columns([1.05, 1.05, 1.35], gap="medium")

    with info_c1:
        st.markdown(
            f"""
            <div class="info-card">
                <div class="info-card-title">Location Details</div>
                <div style="font-size:1.02rem;font-weight:700;color:#0f172a;margin-bottom:0.35rem;">
                    {sel_loc_row['name']}
                </div>
                <span class="gis-badge {farmer_badge_class(active_farmer_meta['color'])}">{active_farmer_meta['label']}</span>
                <span class="gis-badge {site_type_badge_cls}">{sel_site_type}</span>
                <div style="margin-top:0.65rem;font-size:0.87rem;line-height:1.65;color:#334155;">
                    <strong>Location ID:</strong> {selected_loc_id}<br/>
                    <strong>District / Region:</strong> {sel_loc_row['district']}<br/>
                    {dist_home_line}
                    <strong>Coordinates:</strong> {float(sel_loc_row['latitude']):.5f}° N, {float(sel_loc_row['longitude']):.5f}° E<br/>
                    <strong>Agro-Climatic Zone:</strong> {ZONE_LABELS.get(sel_zone, f'Zone {sel_zone}')}<br/>
                    <strong>Annual Peak / Trough:</strong> {sel_extremes['highest_month_name']} ({sel_extremes['highest_score']:.2f}) / {sel_extremes['lowest_month_name']} ({sel_extremes['lowest_score']:.2f})
                </div>
                <div class="disclaimer-strip">{sel_loc_row['notes']}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with info_c2:
        suit_bars_html = (
            score_bar_html("Climate Score", float(sel_suit_row["climate_score"]), wlc_weights["climate"], "#1b6b46")
            + score_bar_html("Land-Cover Score", float(sel_suit_row["landcover_score"]), wlc_weights["landcover"], "#2563eb")
            + score_bar_html("Accessibility Score", float(sel_suit_row["accessibility_score"]), wlc_weights["accessibility"], "#d97706")
        )
        st.markdown(
            f"""
            <div class="info-card">
                <div class="info-card-title">Multi-Criteria Suitability (WLC)</div>
                <div style="display:flex;align-items:baseline;gap:0.6rem;margin-bottom:0.75rem;">
                    <span style="font-size:1.9rem;font-weight:700;color:#0f172a;">{sel_suit_score:.3f}</span>
                    <span class="gis-badge {suitability_badge_class(sel_suit_level)}">{sel_suit_level} Suitability</span>
                </div>
                {suit_bars_html}
                <div class="disclaimer-strip">
                    Computed via <code>suitability.calculate_suitability()</code> (0–1 normalized WLC).
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with info_c3:
        documented_count = int((active_flora_df["Confidence"] == "documented").sum()) if not active_flora_df.empty else 0
        estimated_count = int((active_flora_df["Confidence"] == "estimated").sum()) if not active_flora_df.empty else 0
        st.markdown(
            f"""
            <div class="info-card">
                <div class="info-card-title">Seasonal Forage — {MONTH_NAMES[selected_month - 1]}</div>
                <div style="display:flex;align-items:baseline;gap:0.6rem;margin-bottom:0.45rem;">
                    <span style="font-size:1.9rem;font-weight:700;color:#0f172a;">{sel_forage_val:.3f}</span>
                    <span class="gis-badge {sel_forage_cls}">{sel_forage_cond} Availability</span>
                </div>
                <div style="font-size:0.84rem;color:#475569;margin-bottom:0.45rem;">
                    <strong>{len(active_flora_df)}</strong> flora species active in Zone {sel_zone} during {MONTH_NAMES[selected_month - 1]}
                    ({documented_count} documented, {estimated_count} estimated in <code>bee_flora.csv</code>).
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if not active_flora_df.empty:
            st.dataframe(
                active_flora_df[["Common Name", "Scientific Name", "Nectar", "Pollen", "Confidence"]],
                width="stretch",
                hide_index=True,
                height=175,
            )
        else:
            st.info(f"No flora species recorded for Zone {sel_zone} in {MONTH_NAMES[selected_month - 1]}.")

    st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)
    chart_left, chart_right = st.columns([1.1, 1.0], gap="medium")

    with chart_left:
        trend_fig = build_selected_month_forage_chart(
            calendar=calendar,
            location_id=selected_loc_id,
            locations=locations,
            selected_month=selected_month,
        )
        st.plotly_chart(trend_fig, width="stretch")

    with chart_right:
        heatmap_fig = forage_view.create_forage_heatmap(
            calendar,
            locations=locations,
            title=f"Annual Forage Heatmap — {active_farmer_meta['label']} ({len(locations)} Sites)",
        )
        heatmap_fig.add_vline(
            x=MONTH_SHORT[selected_month - 1],
            line_width=2.5,
            line_dash="dot",
            line_color="#0f172a",
        )
        heatmap_fig.update_layout(height=295, margin=dict(l=10, r=10, t=48, b=32), paper_bgcolor="#ffffff")
        st.plotly_chart(heatmap_fig, width="stretch")


# ---------------------------------------------------------------------------
# TAB 2: WHAT-IF SCENARIO PLANNING
# ---------------------------------------------------------------------------

with tab_whatif:
    baseline_desc = (
        f"{active_farmer_meta['label']} Home Farm (`{home_site_id}`)"
        if is_local_mode
        else "unconstrained baseline (`initial_location=None`)"
    )

    st.markdown(
        f"<div class='section-title'>What-If Scenario Planning — {active_farmer_meta['label']}</div>"
        "<div class='section-subtitle'>Choose an alternative starting/reference site prior to Month 1 "
        "(<code>initial_location</code>) to recalculate the 12-month DP schedule and update the GIS map route above immediately.</div>",
        unsafe_allow_html=True,
    )

    scenario_choices = ["Baseline (No Fixed Start)"] + location_ids

    def _on_scenario_change() -> None:
        st.session_state["relocation_activated"] = True
        st.session_state["pending_map_mode_label"] = "Optimized Migration Route (DP)"

    with st.container(border=True):
        sc_col1, sc_col2, sc_col3, sc_col4 = st.columns([2.2, 1.5, 1.2, 1.5])
        with sc_col1:
            st.selectbox(
                "Scenario starting/reference location (prior to Month 1)",
                options=scenario_choices,
                format_func=lambda opt: (
                    opt if opt == "Baseline (No Fixed Start)" else location_name_map.get(opt, opt)
                ),
                key="scenario_initial_location",
                on_change=_on_scenario_change,
            )

        with sc_col2:
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            if st.button(f"Use Selected ({selected_loc_id})", width="stretch"):
                st.session_state["pending_scenario_location"] = selected_loc_id
                st.session_state["apply_scenario_to_map"] = True
                st.session_state["relocation_activated"] = True
                st.session_state["pending_map_mode_label"] = "Optimized Migration Route (DP)"
                st.rerun()

        with sc_col3:
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            default_reset_label = home_site_id if is_local_mode else "Baseline (No Fixed Start)"
            if st.button(
                "Reset to Default",
                width="stretch",
                disabled=st.session_state["scenario_initial_location"] == default_reset_label,
            ):
                st.session_state["pending_scenario_location"] = default_reset_label
                st.rerun()

        with sc_col4:
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            st.checkbox(
                "Show scenario on GIS map",
                key="apply_scenario_to_map",
                disabled=scenario_initial_loc == default_baseline_start,
            )

        st.caption(
            "**Algorithmic note:** Supplying `initial_location` sets this farmer's starting position before Month 1. "
            "Relocating away in Month 1 incurs directional travel distance and migration penalty."
        )

    base_dp_m = extract_metric_row(baseline_comparison_df, "Dynamic Programming (DP)")
    scen_dp_m = extract_metric_row(scenario_comparison_df, "Dynamic Programming (DP)")
    base_dp_sched = baseline_schedules["dynamic_programming"]
    scen_dp_sched = scenario_schedules["dynamic_programming"]

    if scenario_initial_loc == default_baseline_start:
        hint_site = location_ids[-1]
        st.info(
            f"Currently showing the default baseline ({baseline_desc}). Select another site above "
            f"(for example, **{hint_site}**) or click **Use Selected** to compare a What-If starting scenario "
            "for this farmer."
        )
    else:
        d_obj = float(scen_dp_m["total_objective_score"]) - float(base_dp_m["total_objective_score"])
        d_rew = float(scen_dp_m["total_reward"]) - float(base_dp_m["total_reward"])
        d_dist = float(scen_dp_m["total_travel_distance_km"]) - float(base_dp_m["total_travel_distance_km"])
        d_mig = int(scen_dp_m["num_migrations"]) - int(base_dp_m["num_migrations"])

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Objective Score", f"{float(scen_dp_m['total_objective_score']):.3f}", delta=f"{d_obj:+.3f}")
        m2.metric("Total Reward", f"{float(scen_dp_m['total_reward']):.3f}", delta=f"{d_rew:+.3f}")
        m3.metric("Travel Distance", f"{float(scen_dp_m['total_travel_distance_km']):.1f} km", delta=f"{d_dist:+.1f} km", delta_color="inverse")
        m4.metric("Migrations", f"{int(scen_dp_m['num_migrations'])}", delta=f"{d_mig:+d} · {scen_dp_m['feasibility_status']}", delta_color="off")

        diff_rows = []
        for idx in range(len(base_dp_sched)):
            m_num = int(base_dp_sched.loc[idx, "month"])
            b_loc = str(base_dp_sched.loc[idx, "location_id"])
            s_loc = str(scen_dp_sched.loc[idx, "location_id"])
            s_prev = scen_dp_sched.loc[idx, "previous_location"]
            s_dist = float(scen_dp_sched.loc[idx, "travel_distance"])
            is_changed = b_loc != s_loc or (m_num == 1 and pd.notna(s_prev) and str(s_prev) != s_loc)
            diff_rows.append(
                {
                    "Month": MONTH_SHORT[m_num - 1],
                    "Baseline Site": b_loc,
                    "Scenario Site": s_loc,
                    "Scenario Move": f"{s_prev} → {s_loc} ({s_dist:.1f} km)" if (pd.notna(s_prev) and str(s_prev) != s_loc) else "Stay",
                    "Changed vs Baseline": "Yes" if is_changed else "No",
                }
            )

        scen_greedy_m = extract_metric_row(scenario_comparison_df, "Greedy Baseline")
        dp_gain_in_scen = float(scen_dp_m["total_objective_score"]) - float(scen_greedy_m["total_objective_score"])
        scen_label = scenario_initial_loc or "Free Month-1 Choice"

        summary_msg = (
            f"Starting **{active_farmer_meta['label']}** from **{scen_label}**, DP achieves "
            f"**{float(scen_dp_m['total_objective_score']):.3f}** (Δ **{d_obj:+.3f}** vs. default baseline) "
            f"with **{int(scen_dp_m['num_migrations'])}** migration(s) and **{float(scen_dp_m['total_travel_distance_km']):.1f} km** travel."
        )
        if dp_gain_in_scen > 1e-6:
            summary_msg += f" DP outperforms Greedy by **+{dp_gain_in_scen:.4f}** objective points on this scenario."
        st.success(summary_msg)

        st.markdown("**Month-by-Month Baseline vs. Scenario Schedule Comparison**")
        st.dataframe(pd.DataFrame(diff_rows), width="stretch", hide_index=True)


# ---------------------------------------------------------------------------
# TAB 3: SEASONAL MIGRATION PLAN & TIMELINE
# ---------------------------------------------------------------------------

with tab_migration:
    st.markdown(
        f"<div class='section-title'>Seasonal Migration Plan — {plan_context_label}</div>"
        "<div class='section-subtitle'>Month-by-month colony placement computed by Dynamic Programming. "
        "Switch the Active Farmer or map layer above to inspect Farmer A, B, or C's routes live on the map.</div>",
        unsafe_allow_html=True,
    )

    if is_local_mode:
        dp_stops = []
        for loc_id in active_dp_schedule["location_id"].tolist():
            if not dp_stops or dp_stops[-1] != loc_id:
                dp_stops.append(loc_id)
        gr_stops = []
        for loc_id in active_greedy_schedule["location_id"].tolist():
            if not gr_stops or gr_stops[-1] != loc_id:
                gr_stops.append(loc_id)
        st.info(
            f"**{active_farmer_meta['label']} Low-Foraging Relocation Summary:** "
            f"DP recommends **{' → '.join(dp_stops)}** "
            f"(score **{float(active_dp_metrics['total_objective_score']):.4f}**, "
            f"{int(active_dp_metrics['num_migrations'])} moves, {float(active_dp_metrics['total_travel_distance_km']):.1f} km), "
            f"compared to Greedy's **{' → '.join(gr_stops)}** "
            f"(score **{float(active_greedy_metrics['total_objective_score']):.4f}**, "
            f"{int(active_greedy_metrics['num_migrations'])} moves, {float(active_greedy_metrics['total_travel_distance_km']):.1f} km). "
            f"DP advantage: **{dp_vs_greedy_delta:+.4f}**."
        )

    timeline_fig = build_migration_timeline_chart(
        schedule_df=active_dp_schedule,
        locations=locations,
        selected_month=selected_month,
        title=f"12-Month DP Colony Timeline ({plan_context_label}) — Active Month Outlined",
    )
    st.plotly_chart(timeline_fig, width="stretch")

    if int(active_dp_metrics["num_migrations"]) == 0:
        st.info(
            f"**Zero-migration optimum:** Under the current weights (α={alpha:.2f}, β={beta:.2f}, "
            f"λ_dist={lambda_distance:.2f}, λ_mig={lambda_migration:.2f}), keeping the colony at "
            f"**{active_dp_schedule['location_id'].iloc[0]}** all year maximizes net objective score."
        )

    st.dataframe(
        format_schedule_display(active_dp_schedule, locations),
        width="stretch",
        hide_index=True,
    )


# ---------------------------------------------------------------------------
# TAB 4: ALGORITHM COMPARISON — DYNAMIC PROGRAMMING VS GREEDY
# ---------------------------------------------------------------------------

with tab_comparison:
    st.markdown(
        f"<div class='section-title'>Algorithm Comparison — {active_farmer_meta['label']} (DP vs. Greedy)</div>"
        f"<div class='section-subtitle'>Evaluated on identical inputs via <code>evaluation.compare_algorithms()</code> "
        f"({plan_context_label} · {distance_label}).</div>",
        unsafe_allow_html=True,
    )

    comp_left, comp_right = st.columns(2, gap="medium")

    with comp_left:
        st.markdown(
            f"""
            <div class="info-card">
                <div class="info-card-title">Dynamic Programming (Global Optimum)</div>
                <div style="font-size:1.6rem;font-weight:700;color:#1b6b46;">
                    {float(active_dp_metrics['total_objective_score']):.4f}
                    <span class="gis-badge badge-high">{active_dp_metrics['feasibility_status']}</span>
                </div>
                <div style="margin-top:0.55rem;font-size:0.87rem;line-height:1.7;color:#334155;">
                    <strong>Total Reward:</strong> {float(active_dp_metrics['total_reward']):.4f}<br/>
                    <strong>Total Transition Cost:</strong> {float(active_dp_metrics['total_transition_cost']):.4f}<br/>
                    <strong>Travel Distance:</strong> {float(active_dp_metrics['total_travel_distance_km']):.2f} km<br/>
                    <strong>Migrations:</strong> {int(active_dp_metrics['num_migrations'])}<br/>
                    <strong>Execution Time:</strong> {float(active_dp_metrics['execution_time_ms']):.3f} ms
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with comp_right:
        st.markdown(
            f"""
            <div class="info-card">
                <div class="info-card-title">Greedy Baseline (Myopic Month-by-Month)</div>
                <div style="font-size:1.6rem;font-weight:700;color:#c2410c;">
                    {float(active_greedy_metrics['total_objective_score']):.4f}
                    <span class="gis-badge badge-medium">{active_greedy_metrics['feasibility_status']}</span>
                </div>
                <div style="margin-top:0.55rem;font-size:0.87rem;line-height:1.7;color:#334155;">
                    <strong>Total Reward:</strong> {float(active_greedy_metrics['total_reward']):.4f}<br/>
                    <strong>Total Transition Cost:</strong> {float(active_greedy_metrics['total_transition_cost']):.4f}<br/>
                    <strong>Travel Distance:</strong> {float(active_greedy_metrics['total_travel_distance_km']):.2f} km<br/>
                    <strong>Migrations:</strong> {int(active_greedy_metrics['num_migrations'])}<br/>
                    <strong>Execution Time:</strong> {float(active_greedy_metrics['execution_time_ms']):.3f} ms
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)

    if dp_vs_greedy_delta > 1e-6:
        st.success(
            f"**Why DP outperforms Greedy for {active_farmer_meta['label']} (+{dp_vs_greedy_delta:.4f} objective score):** "
            "Dynamic Programming evaluates all 12 months jointly, choosing relocatable spots that sustain forage across "
            "multiple dearth months and avoiding unnecessary extra moves. Greedy makes myopic one-month choices and gets "
            "pulled into short-lived bloom peaks. *(Results reflect the active farmer's dataset and weights.)*"
        )
    elif dp_vs_greedy_delta < -1e-6:
        st.warning(f"Greedy scored higher by {-dp_vs_greedy_delta:.4f}; verify constraints and input consistency.")
    else:
        st.info(
            "**Equal score on this input:** Both Dynamic Programming and Greedy produce the same objective score "
            f"(**{float(active_dp_metrics['total_objective_score']):.4f}**) for the current settings."
        )

    vc1, vc2 = st.columns(2, gap="medium")

    with vc1:
        fig_scores = go.Figure(
            data=[
                go.Bar(
                    name="Total Reward",
                    x=active_comparison_df["algorithm"],
                    y=active_comparison_df["total_reward"],
                    marker_color="#1b6b46",
                    text=[f"{v:.3f}" for v in active_comparison_df["total_reward"]],
                    textposition="outside",
                ),
                go.Bar(
                    name="Transition Cost",
                    x=active_comparison_df["algorithm"],
                    y=active_comparison_df["total_transition_cost"],
                    marker_color="#dc2626",
                    text=[f"{v:.3f}" for v in active_comparison_df["total_transition_cost"]],
                    textposition="outside",
                ),
                go.Bar(
                    name="Net Objective Score",
                    x=active_comparison_df["algorithm"],
                    y=active_comparison_df["total_objective_score"],
                    marker_color="#2563eb",
                    text=[f"{v:.3f}" for v in active_comparison_df["total_objective_score"]],
                    textposition="outside",
                ),
            ]
        )
        fig_scores.update_layout(
            title=dict(text="Objective, Reward & Transition Cost", x=0.01, xanchor="left"),
            barmode="group",
            template="plotly_white",
            paper_bgcolor="#ffffff",
            height=330,
            margin=dict(l=10, r=10, t=50, b=68),
            legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_scores, width="stretch")

    with vc2:
        fig_ops = go.Figure(
            data=[
                go.Bar(
                    name="Travel Distance (km)",
                    x=active_comparison_df["algorithm"],
                    y=active_comparison_df["total_travel_distance_km"],
                    marker_color="#d97706",
                    text=[f"{v:.1f} km" for v in active_comparison_df["total_travel_distance_km"]],
                    textposition="outside",
                ),
            ]
        )
        fig_ops.update_layout(
            title=dict(text="Total Travel Distance (km)", x=0.01, xanchor="left"),
            template="plotly_white",
            paper_bgcolor="#ffffff",
            height=330,
            margin=dict(l=10, r=10, t=50, b=40),
            showlegend=False,
        )
        st.plotly_chart(fig_ops, width="stretch")

    with st.expander("Inspect side-by-side DP vs. Greedy monthly schedules & raw metrics table", expanded=is_local_mode):
        side_by_side = pd.DataFrame(
            {
                "Month": [MONTH_SHORT[int(m) - 1] for m in active_dp_schedule["month"]],
                "DP Location": active_dp_schedule["location_id"].values,
                "DP Distance (km)": active_dp_schedule["travel_distance"].round(2).values,
                "Greedy Location": active_greedy_schedule["location_id"].values,
                "Greedy Distance (km)": active_greedy_schedule["travel_distance"].round(2).values,
                "Match": [
                    "Same" if d == g else "Differs"
                    for d, g in zip(active_dp_schedule["location_id"], active_greedy_schedule["location_id"])
                ],
            }
        )
        st.dataframe(side_by_side, width="stretch", hide_index=True)
        st.dataframe(active_comparison_df, width="stretch", hide_index=True)


# ---------------------------------------------------------------------------
# COMPACT METHODOLOGY & ACADEMIC INTEGRITY FOOTER
# ---------------------------------------------------------------------------

st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)
with st.expander("Methodology, Research Context & Data Limitations", expanded=False):
    m_left, m_right = st.columns(2)
    with m_left:
        st.markdown(
            """
            **System Architecture & Multi-Farmer Optimization**
            - **3 Full-Featured Farmers (Chikkamagaluru):** Farmer A (Green), Farmer B (Blue), and Farmer C (Red) each have an established Home Apiary Farm (`*_CKM_A`) and nearby Relocatable Spots (`*_CKM_B..D`), plus dynamic click-to-add spots that enter live optimization immediately.
            - **Suitability (`suitability.py`):** Weighted Linear Combination (WLC) over climate, land-cover, and accessibility.
            - **Seasonal Forage (`forage.py`):** Grounded in 15 Karnataka bee-flora species (`data/bee_flora.csv`) across agro-climatic zones (Zone 9 Hilly, Zone 7 Transition, Zone 6 Dry), plus illustrative local micro-habitat profiles.
            - **Dynamic Programming (`optimizer.py`) vs. Greedy (`baseline.py`):** Evaluated fairly on identical inputs via `evaluation.py`.
            """
        )
    with m_right:
        st.markdown(
            """
            **Research Inspiration & Data Integrity**
            - Inspired by *Kotovs & Zacepins (2023), "GIS-Based Interactive Map to Improve Scheduling Beekeeping Activities" (Agriculture)*.
            - **Illustrative local & sample coordinates:** Candidate site coordinates, local micro-habitat forage profiles, and user-placed spots are illustrative academic planning data — **not** field-surveyed apiary recommendations.
            - **No fabricated live telemetry:** No simulated hive sensors, live weather feeds, or field boundary polygons are invented.
            """
        )

st.caption(
    "Advanced Algorithms EL Project | Apiculture Location & Seasonal Planning | "
    "Multi-Farmer Academic Prototype (Chikkamagaluru & Karnataka, India)"
)
