"""
map_view.py — Interactive Map and Geospatial Visualization
Owner: Jnanesh

Apiculture Location and Seasonal Planning (Advanced Algorithms EL project)

This module ONLY visualises results. It does not calculate suitability scores
(Mansi: suitability.py) and does not calculate migration routes (Arya:
optimizer.py / Surya: baseline.py). It draws whatever it is given.

Public API
----------
    render_map_section(locations, ...)   # ONE call for app.py: controls + map + legend + route table
    render_map(locations, ...)           # just the map inside Streamlit
    build_map(locations, ...) -> folium.Map   # no Streamlit needed (tests, HTML export)
    route_summary(locations, schedule) -> DataFrame
    load_locations / load_schedule / load_forage
    sample_locations / sample_schedule / sample_baseline_schedule / sample_forage   (SIMULATED)

Arguments shared by build_map / render_map / render_map_section
---------------------------------------------------------------
locations : DataFrame, required. Needs location_id, name, latitude, longitude.
            Optional: climate_score, landcover_score, accessibility_score,
            suitability_score.
suitability : optional. dict {id: score}, Series indexed by id, DataFrame
            (location_id, suitability_score), or a list aligned with the rows
            of `locations`. Scores are expected in 0-1. Overrides any column.
schedule  : optional optimized schedule from Arya. DataFrame (month, location_id)
            or a list of location_ids in visiting order. Row order is the visiting
            order (a 'step'/'order' column, if present, is used instead).
compare_schedule : optional second schedule (e.g. Surya's Greedy baseline),
            drawn as a dashed orange line for visual comparison.
forage    : optional DataFrame (location_id, month, forage_score) from Abhigna.
month     : optional int 1-12. Shows that month's forage in tooltips/popups and
            highlights where the optimized schedule places the colonies.
color_by  : "suitability" (default) or "forage" (that month's forage score,
            same thresholds). Requires forage + month for "forage".

Visual encoding (documented thresholds — same for suitability and forage)
------------------------------------------------------------------------
    score >= 0.70          -> High   -> green  (#1a9850)
    0.40 <= score < 0.70   -> Medium -> yellow (#f1c40f)
    score <  0.40          -> Low    -> red    (#d73027)
    missing                -> N/A    -> grey   (#7f7f7f)
Marker radius grows with the score. Route = solid blue arrowed line with
numbered stop badges; comparison route = dashed orange line. The location
occupied in the selected month gets a pulsing ring.

Column-name tolerance: common variants (lat/lon/lng, id, Location_ID,
suitability, Month, month names like "Jan") are accepted and renamed to the
shared schema, so small format differences between teammates don't break the map.
"""

from __future__ import annotations

import math
import warnings
from typing import Optional, Union

import folium
import pandas as pd

# ----------------------------------------------------------------------------
# Visual encoding constants (change here only, and update MAP_README.md)
# ----------------------------------------------------------------------------
HIGH_THRESHOLD = 0.70
MEDIUM_THRESHOLD = 0.40

LEVEL_COLORS = {
    "High": "#1a9850",
    "Medium": "#f1c40f",
    "Low": "#d73027",
    "N/A": "#7f7f7f",
}
ROUTE_COLOR = "#1f4e9c"      # optimized schedule
COMPARE_COLOR = "#e67e22"    # baseline / comparison schedule
CURRENT_COLOR = "#8e44ad"    # where colonies are in the selected month
SELECTED_COLOR = "#0f766e"   # currently selected candidate site
FORAGING_RADIUS_COLOR = "#d97706"  # illustrative bee-foraging radius

FARMER_PIN_COLORS = {
    "green": {"hex": "#1a9850", "folium": "green", "label": "Farmer A (Green)"},
    "blue": {"hex": "#2563eb", "folium": "blue", "label": "Farmer B (Blue)"},
    "red": {"hex": "#dc2626", "folium": "red", "label": "Farmer C (Red)"},
}

SITE_TYPES = ("Apiary Location", "Relocatable Location")

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_MONTH_LOOKUP = {**{n.lower(): i + 1 for i, n in enumerate(MONTH_NAMES)},
                 **{n.lower(): i + 1 for i, n in enumerate(
                     ["January", "February", "March", "April", "May", "June", "July",
                      "August", "September", "October", "November", "December"])}}

REQUIRED_LOCATION_COLUMNS = ["location_id", "name", "latitude", "longitude"]

_ALIASES = {
    "location_id": ["location_id", "locationid", "loc_id", "id", "location", "site_id"],
    "name": ["name", "location_name", "site_name", "place", "place_name"],
    "latitude": ["latitude", "lat", "y"],
    "longitude": ["longitude", "lon", "lng", "long", "x"],
    "suitability_score": ["suitability_score", "suitability", "suitability_index",
                          "score", "wlc_score", "final_score"],
    "month": ["month", "month_num", "month_number", "mon"],
    "forage_score": ["forage_score", "forage", "forage_availability", "score"],
    "climate_score": ["climate_score", "climate"],
    "landcover_score": ["landcover_score", "land_cover_score", "landcover", "land_cover"],
    "accessibility_score": ["accessibility_score", "accessibility"],
}


def _standardise_columns(df: pd.DataFrame, wanted: list) -> pd.DataFrame:
    """Rename common column-name variants to the shared schema (case/space insensitive).
    Only renames a column if the canonical name is not already present."""
    norm = {c: str(c).strip().lower().replace(" ", "_").replace("-", "_") for c in df.columns}
    rename = {}
    present = set(norm.values())
    for canon in wanted:
        if canon in df.columns:
            continue
        for alias in _ALIASES.get(canon, [canon]):
            match = [c for c, n in norm.items() if n == alias and c not in rename]
            if match:
                rename[match[0]] = canon
                break
        else:
            if canon in present:  # differs only by case/spaces
                rename[[c for c, n in norm.items() if n == canon][0]] = canon
    return df.rename(columns=rename)


def _to_month(v) -> Optional[int]:
    """Accept 1-12, '4', 'Apr', 'April'. Returns None if not understood."""
    if pd.isna(v):
        return None
    s = str(v).strip().lower()
    if s in _MONTH_LOOKUP:
        return _MONTH_LOOKUP[s]
    try:
        m = int(float(s))
        return m if 1 <= m <= 12 else None
    except ValueError:
        return None


# ----------------------------------------------------------------------------
# Sample data — clearly SIMULATED, only for independent development/testing.
# ----------------------------------------------------------------------------
def sample_locations() -> pd.DataFrame:
    """SIMULATED sample locations (not field data). Coordinates are arbitrary
    points in central Karnataka chosen only so the map has something to show."""
    rows = [
        ("L1", "Sample Location 1", 15.35, 76.15, 0.80, 0.70, 0.90),
        ("L2", "Sample Location 2", 15.60, 76.40, 0.70, 0.90, 0.60),
        ("L3", "Sample Location 3", 15.15, 75.90, 0.60, 0.50, 0.70),
        ("L4", "Sample Location 4", 14.95, 76.35, 0.40, 0.30, 0.50),
        ("L5", "Sample Location 5", 15.45, 75.70, 0.90, 0.80, 0.70),
        ("L6", "Sample Location 6", 14.80, 75.95, 0.30, 0.40, 0.20),
        ("L7", "Sample Location 7", 15.80, 76.05, 0.60, 0.70, 0.50),
        ("L8", "Sample Location 8", 15.05, 76.60, 0.50, 0.60, 0.80),
    ]
    df = pd.DataFrame(rows, columns=[
        "location_id", "name", "latitude", "longitude",
        "climate_score", "landcover_score", "accessibility_score"])
    # Placeholder equal-weight score ONLY so markers have colours before
    # Mansi's suitability.py is available. Not the project's suitability model.
    df["suitability_score"] = (
        df[["climate_score", "landcover_score", "accessibility_score"]]
        .mean(axis=1).round(3))
    return df


def sample_schedule() -> pd.DataFrame:
    """SIMULATED 12-month 'optimized' schedule in the agreed format (month, location_id)."""
    seq = ["L5", "L5", "L1", "L1", "L2", "L2", "L7", "L7", "L3", "L3", "L5", "L5"]
    return pd.DataFrame({"month": list(range(1, 13)), "location_id": seq})


def sample_baseline_schedule() -> pd.DataFrame:
    """SIMULATED 'greedy baseline' schedule, only to demo the comparison overlay."""
    seq = ["L5", "L1", "L8", "L2", "L7", "L2", "L3", "L5", "L4", "L3", "L1", "L5"]
    return pd.DataFrame({"month": list(range(1, 13)), "location_id": seq})


def sample_forage() -> pd.DataFrame:
    """SIMULATED monthly forage scores in Abhigna's long format."""
    rows = []
    for i, loc in enumerate(sample_locations()["location_id"]):
        for m in range(1, 13):
            val = 0.5 + 0.45 * math.cos((m - (1 + 1.5 * i)) / 12 * 2 * math.pi)
            rows.append((loc, m, round(max(0.0, min(1.0, val)), 2)))
    return pd.DataFrame(rows, columns=["location_id", "month", "forage_score"])


# ----------------------------------------------------------------------------
# Loading and validation
# ----------------------------------------------------------------------------
def load_locations(path: str = "data/locations.csv") -> pd.DataFrame:
    return validate_locations(pd.read_csv(path))


def load_schedule(path: str = "results/optimized_schedule.csv") -> pd.DataFrame:
    return pd.read_csv(path)


def load_forage(path: str = "data/flowering_calendar.csv") -> pd.DataFrame:
    return validate_forage(pd.read_csv(path))


def validate_locations(df: pd.DataFrame) -> pd.DataFrame:
    """Check the shared schema and clean types. Raises ValueError with a clear
    message so integration problems are easy to spot."""
    df = _standardise_columns(df, REQUIRED_LOCATION_COLUMNS + [
        "suitability_score", "climate_score", "landcover_score", "accessibility_score"])
    if "name" not in df.columns and "location_id" in df.columns:
        df = df.assign(name=df["location_id"])
    missing = [c for c in REQUIRED_LOCATION_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"locations is missing required columns: {missing}. "
                         f"Expected at least {REQUIRED_LOCATION_COLUMNS}. "
                         f"Got: {list(df.columns)}")
    df = df.copy()
    df["location_id"] = df["location_id"].astype(str).str.strip()
    df["name"] = df["name"].fillna(df["location_id"]).astype(str)
    if df["location_id"].duplicated().any():
        dups = df.loc[df["location_id"].duplicated(), "location_id"].tolist()
        raise ValueError(f"Duplicate location_id values: {dups}")
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    bad = df[df["latitude"].isna() | df["longitude"].isna()
             | ~df["latitude"].between(-90, 90)
             | ~df["longitude"].between(-180, 180)]
    if not bad.empty:
        raise ValueError(f"Invalid coordinates for: {bad['location_id'].tolist()}")
    # Karnataka sanity check: lat/lon swapped is a very common CSV mistake
    if df["latitude"].between(70, 80).all() and df["longitude"].between(10, 20).all():
        warnings.warn("latitude/longitude look swapped (lat ~70-80, lon ~10-20). "
                      "Check data/locations.csv.")
    return df


def validate_forage(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise Abhigna's forage table to location_id, month (int), forage_score."""
    df = _standardise_columns(df, ["location_id", "month", "forage_score"])
    missing = [c for c in ["location_id", "month", "forage_score"] if c not in df.columns]
    if missing:
        raise ValueError(f"forage is missing columns: {missing}. Got: {list(df.columns)}")
    df = df.copy()
    df["location_id"] = df["location_id"].astype(str).str.strip()
    df["month"] = df["month"].map(_to_month)
    bad = df["month"].isna().sum()
    if bad:
        warnings.warn(f"{bad} forage rows have an unrecognised month and are ignored.")
    df = df.dropna(subset=["month"])
    df["month"] = df["month"].astype(int)
    df["forage_score"] = pd.to_numeric(df["forage_score"], errors="coerce")
    return df


def _attach_suitability(locations: pd.DataFrame, suitability) -> pd.DataFrame:
    """Return a copy of locations with a numeric `suitability_score` column."""
    df = locations.copy()
    if suitability is not None:
        if isinstance(suitability, pd.DataFrame):
            s = _standardise_columns(suitability, ["location_id", "suitability_score"])
            if "location_id" not in s.columns:      # indexed by id
                s = s.reset_index().rename(columns={s.index.name or "index": "location_id"})
            col = "suitability_score" if "suitability_score" in s.columns \
                else [c for c in s.columns if c != "location_id"][-1]
            mapping = dict(zip(s["location_id"].astype(str).str.strip(), s[col]))
        elif isinstance(suitability, pd.Series):
            if suitability.index.equals(pd.RangeIndex(len(suitability))) \
                    and len(suitability) == len(df) \
                    and not set(df["location_id"]) & set(map(str, suitability.index)):
                mapping = dict(zip(df["location_id"], suitability.tolist()))
            else:
                mapping = {str(k).strip(): v for k, v in suitability.items()}
        elif isinstance(suitability, dict):
            mapping = {str(k).strip(): v for k, v in suitability.items()}
        else:  # list / numpy array aligned with rows
            values = list(suitability)
            if len(values) != len(df):
                raise ValueError(f"suitability list has {len(values)} values but "
                                 f"locations has {len(df)} rows")
            mapping = dict(zip(df["location_id"], values))
        df["suitability_score"] = df["location_id"].map(mapping)
        missing = df.loc[df["suitability_score"].isna(), "location_id"].tolist()
        if missing:
            warnings.warn(f"No suitability score for: {missing} (shown grey)")
    if "suitability_score" not in df.columns:
        df["suitability_score"] = float("nan")
    df["suitability_score"] = pd.to_numeric(df["suitability_score"], errors="coerce")
    if df["suitability_score"].max(skipna=True) > 1.0:
        warnings.warn("Suitability scores exceed 1.0; the map expects 0-1 normalised "
                      "scores. Colours may be misleading — please normalise in suitability.py.")
    return df


def _normalise_schedule(schedule, valid_ids) -> pd.DataFrame:
    """Turn a schedule (DataFrame or list) into DataFrame[step, month, location_id]
    in visiting order. Unknown location IDs raise an error rather than being
    silently dropped."""
    if schedule is None:
        return pd.DataFrame(columns=["step", "month", "location_id"])
    if isinstance(schedule, pd.DataFrame):
        sch = _standardise_columns(schedule, ["location_id", "month"])
        if "location_id" not in sch.columns:
            raise ValueError(f"schedule needs a 'location_id' column. Got: {list(sch.columns)}")
        sch = sch.copy()
        order_col = next((c for c in sch.columns
                          if str(c).strip().lower() in ("step", "order", "sequence")), None)
        if order_col is not None:
            sch = sch.sort_values(order_col)
        if "month" in sch.columns:
            months = sch["month"].map(_to_month)
            if months.isna().any():
                raise ValueError("schedule has invalid month values: "
                                 f"{sch.loc[months.isna(), 'month'].tolist()}")
            sch["month"] = months.astype(int)
        else:
            sch["month"] = range(1, len(sch) + 1)
    else:
        ids = list(schedule)
        sch = pd.DataFrame({"month": [(i % 12) + 1 for i in range(len(ids))],
                            "location_id": ids})
    sch["location_id"] = sch["location_id"].astype(str).str.strip()
    unknown = sorted(set(sch["location_id"]) - set(valid_ids))
    if unknown:
        raise ValueError(f"Schedule contains location IDs not in locations: {unknown}")
    sch = sch.reset_index(drop=True)
    sch["step"] = range(1, len(sch) + 1)
    return sch[["step", "month", "location_id"]]


def _stops(sch: pd.DataFrame) -> list:
    """Collapse consecutive months at the same location: [(location_id, [months])]."""
    stops = []
    for _, r in sch.iterrows():
        if stops and stops[-1][0] == r["location_id"]:
            stops[-1][1].append(r["month"])
        else:
            stops.append((r["location_id"], [r["month"]]))
    return stops


# ----------------------------------------------------------------------------
# Encoding helpers
# ----------------------------------------------------------------------------
def suitability_level(score: Optional[float]) -> str:
    """Map a 0-1 score to High / Medium / Low / N/A."""
    try:
        if score is None or pd.isna(score):
            return "N/A"
    except (TypeError, ValueError):
        return "N/A"
    if score >= HIGH_THRESHOLD:
        return "High"
    if score >= MEDIUM_THRESHOLD:
        return "Medium"
    return "Low"


def suitability_color(score: Optional[float]) -> str:
    return LEVEL_COLORS[suitability_level(score)]


def _month_label(m) -> str:
    mm = _to_month(m)
    return MONTH_NAMES[mm - 1] if mm else str(m)


def _fmt(v) -> str:
    try:
        return "—" if pd.isna(v) else f"{float(v):.2f}"
    except (TypeError, ValueError):
        return str(v)


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace("'", "&#39;").replace('"', "&quot;"))


def _popup_html(row, forage_row: Optional[pd.Series], month: Optional[int],
                visits: list, compare_visits: list) -> str:
    level = suitability_level(row["suitability_score"])
    color = LEVEL_COLORS[level]
    site_type_html = ""
    if "site_type" in row.index and pd.notna(row["site_type"]):
        st_type = str(row["site_type"])
        st_bg = "#1b6b46" if st_type == "Apiary Farm" else "#2563eb"
        site_type_html = (
            f"<span style='background:{st_bg};color:#fff;padding:1px 6px;"
            f"border-radius:8px;font-size:11px'>{_esc(st_type)}</span><br>"
        )
    parts = [
        "<div style='font-family:Arial,sans-serif;font-size:12px;min-width:210px'>",
        f"<b style='font-size:14px'>{_esc(row['name'])}</b><br>",
        site_type_html,
        f"<span style='color:#555'>ID: {_esc(row['location_id'])}</span><br>",
        f"<span style='color:#555'>Lat/Lon: {row['latitude']:.4f}, {row['longitude']:.4f}</span>",
        "<hr style='margin:5px 0'>",
        f"<b>Suitability:</b> {_fmt(row['suitability_score'])} "
        f"<span style='background:{color};color:{'#000' if level == 'Medium' else '#fff'};"
        f"padding:1px 6px;border-radius:8px'>{level}</span><br>",
    ]
    for col, label in [("climate_score", "Climate"), ("landcover_score", "Land cover"),
                       ("accessibility_score", "Accessibility")]:
        if col in row.index:
            parts.append(f"<span style='color:#555'>{label}: {_fmt(row[col])}</span><br>")

    if forage_row is not None and len(forage_row):
        parts.append("<hr style='margin:5px 0'><b>Monthly forage score</b>")
        if month is not None and month in forage_row.index:
            parts.append(f"<br>{_month_label(month)}: <b>{_fmt(forage_row[month])}</b>")
        cells = []
        for m in range(1, 13):
            v = forage_row.get(m, float("nan"))
            shade = "#eee" if pd.isna(v) else \
                f"rgba(26,152,80,{0.15 + 0.85 * max(0.0, min(1.0, float(v))):.2f})"
            border = "2px solid #000" if month == m else "1px solid #ccc"
            cells.append(
                f"<td title='{_month_label(m)}: {_fmt(v)}' style='background:{shade};"
                f"border:{border};width:14px;height:14px;padding:0'></td>")
        parts.append("<table style='border-collapse:collapse;margin-top:3px'><tr>"
                     + "".join(cells) + "</tr><tr>"
                     + "".join(f"<td style='font-size:8px;text-align:center'>{n[0]}</td>"
                               for n in MONTH_NAMES)
                     + "</tr></table>")

    if visits:
        parts.append("<hr style='margin:5px 0'><b>Optimized route:</b> "
                     + ", ".join(_month_label(m) for m in visits))
    if compare_visits:
        parts.append(f"<br><b style='color:{COMPARE_COLOR}'>Baseline route:</b> "
                     + ", ".join(_month_label(m) for m in compare_visits))
    parts.append("</div>")
    return "".join(parts)


def _legend_html(color_by: str, month, has_route: bool, has_compare: bool,
                 has_current: bool, sample: bool,
                 has_selected: bool = False,
                 foraging_radius_km: Optional[float] = None,
                 route_name: str = "Optimized route",
                 route_color: str = ROUTE_COLOR,
                 compare_name: str = "Baseline route",
                 has_farmer_pins: bool = False,
                 local_radius_km: Optional[float] = None) -> str:
    if color_by == "farmer":
        title = "Farmer Pins & Site Types"
        items = (
            "<div><span style='display:inline-block;width:11px;height:11px;border-radius:50%;"
            "background:#1a9850;margin-right:6px;border:1px solid #333'></span>Farmer A (Green)</div>"
            "<div><span style='display:inline-block;width:11px;height:11px;border-radius:50%;"
            "background:#2563eb;margin-right:6px;border:1px solid #333'></span>Farmer B (Blue)</div>"
            "<div><span style='display:inline-block;width:11px;height:11px;border-radius:50%;"
            "background:#dc2626;margin-right:6px;border:1px solid #333'></span>Farmer C (Red)</div>"
            "<div style='margin-top:3px'>🏠 Apiary Location &nbsp;|&nbsp; 🚩 Relocatable</div>"
        )
    else:
        title = "Suitability" if color_by == "suitability" else \
            f"Forage ({_month_label(month)})"
        items = "".join(
            f"<div><span style='display:inline-block;width:12px;height:12px;border-radius:50%;"
            f"background:{LEVEL_COLORS[k]};margin-right:6px;border:1px solid #333'></span>{txt}</div>"
            for k, txt in [("High", f"High (&ge; {HIGH_THRESHOLD:.2f})"),
                           ("Medium", f"Medium ({MEDIUM_THRESHOLD:.2f} – {HIGH_THRESHOLD:.2f})"),
                           ("Low", f"Low (&lt; {MEDIUM_THRESHOLD:.2f})"),
                           ("N/A", "No score")])
    extra = ""
    if has_farmer_pins and color_by != "farmer":
        extra += (
            "<div style='margin-top:4px;border-top:1px solid #e2e8f0;padding-top:3px'>"
            "<b>Farmer Pins:</b> "
            "<span style='color:#1a9850'>●</span> A (Green) "
            "<span style='color:#2563eb'>●</span> B (Blue) "
            "<span style='color:#dc2626'>●</span> C (Red)</div>"
            "<div>🏠 Apiary Location · 🚩 Relocatable</div>"
        )
    if has_selected:
        extra += (f"<div style='margin-top:4px'><span style='display:inline-block;width:10px;height:10px;"
                  f"border-radius:50%;border:3px solid {SELECTED_COLOR};margin-right:6px;"
                  f"vertical-align:middle'></span>Selected site</div>")
    if foraging_radius_km is not None and foraging_radius_km > 0:
        extra += (f"<div><span style='display:inline-block;width:10px;height:10px;"
                  f"border-radius:50%;border:2px dashed {FORAGING_RADIUS_COLOR};"
                  f"background:rgba(217,119,6,0.18);margin-right:6px;"
                  f"vertical-align:middle'></span>Foraging radius ({foraging_radius_km:.1f} km, illustrative)</div>")
    if local_radius_km is not None and local_radius_km > 0:
        extra += (f"<div><span style='display:inline-block;width:10px;height:10px;"
                  f"border-radius:50%;border:2px dotted #475569;margin-right:6px;"
                  f"vertical-align:middle'></span>Local radius ({local_radius_km:.0f} km from Home)</div>")
    if has_route:
        extra += (f"<div style='margin-top:4px'><span style='display:inline-block;width:18px;"
                  f"border-top:3px solid {route_color};margin-right:6px;vertical-align:middle'>"
                  f"</span>{_esc(route_name)}</div>")
    if has_compare:
        extra += (f"<div><span style='display:inline-block;width:18px;"
                  f"border-top:3px dashed {COMPARE_COLOR};margin-right:6px;"
                  f"vertical-align:middle'></span>{_esc(compare_name)}</div>")
    if has_current:
        extra += (f"<div><span style='display:inline-block;width:10px;height:10px;"
                  f"border-radius:50%;border:3px solid {CURRENT_COLOR};margin-right:6px;"
                  f"vertical-align:middle'></span>Colonies in {_month_label(month)}</div>")
    if sample:
        extra += ("<div style='margin-top:4px;color:#b00;font-weight:bold'>"
                  "SAMPLE / SIMULATED DATA</div>")
    return ("<div style='position:fixed;bottom:26px;right:12px;z-index:9999;background:rgba(255,255,255,0.95);"
            "padding:6px 10px;border:1px solid #cbd5e1;border-radius:8px;font:11px/1.38 Arial,sans-serif;"
            "box-shadow:0 2px 8px rgba(15,23,42,.16)'>"
            f"<b>{title}</b>{items}{extra}</div>")


def _screen_angle(lat1, lon1, lat2, lon2) -> float:
    """Clockwise angle from 'up' (north) of the segment as drawn on a Web-Mercator
    map, in degrees. Used to rotate arrow heads so they lie along the line."""
    def merc_y(lat):
        return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    dx = math.radians(lon2 - lon1)
    dy = merc_y(lat2) - merc_y(lat1)
    return (math.degrees(math.atan2(dx, dy)) + 360) % 360


# ----------------------------------------------------------------------------
# Main function
# ----------------------------------------------------------------------------
def build_map(locations: pd.DataFrame,
              suitability=None,
              schedule: Union[pd.DataFrame, list, None] = None,
              forage: Optional[pd.DataFrame] = None,
              month: Optional[int] = None,
              show_route: bool = True,
              compare_schedule: Union[pd.DataFrame, list, None] = None,
              color_by: str = "suitability",
              sample: bool = False,
              tiles: str = "OpenStreetMap",
              selected_location: Optional[str] = None,
              foraging_radius_km: Optional[float] = None,
              initial_location: Optional[str] = None,
              route_name: str = "Optimized route",
              route_color: str = ROUTE_COLOR,
              compare_name: str = "Baseline route",
              custom_spots: Optional[list[dict]] = None,
              draft_spot: Optional[tuple[float, float]] = None,
              local_radius_km: Optional[float] = None,
              home_location: Optional[str] = None,
              show_legend: bool = True) -> folium.Map:
    """Build and return a folium.Map. Does not compute anything algorithmic:
    suitability and routes are drawn exactly as provided."""
    df = _attach_suitability(validate_locations(locations), suitability)
    ids = df["location_id"]
    valid_id_set = set(ids)
    month = _to_month(month) if month is not None else None
    sch = _normalise_schedule(schedule if show_route else None, ids)
    cmp_sch = _normalise_schedule(compare_schedule if show_route else None, ids)

    if selected_location is not None and str(selected_location).strip() in valid_id_set:
        selected_location = str(selected_location).strip()
    else:
        selected_location = None

    if initial_location is not None and str(initial_location).strip() in valid_id_set:
        initial_location = str(initial_location).strip()
    else:
        initial_location = None

    if home_location is not None and str(home_location).strip() in valid_id_set:
        home_location = str(home_location).strip()
    else:
        home_location = None

    forage_wide = None
    if forage is not None and not forage.empty:
        f = validate_forage(forage)
        forage_wide = f.pivot_table(index="location_id", columns="month",
                                    values="forage_score", aggfunc="mean")

    if color_by not in ("suitability", "forage", "farmer"):
        raise ValueError("color_by must be 'suitability', 'forage', or 'farmer'")
    if color_by == "forage" and (forage_wide is None or month is None):
        warnings.warn("color_by='forage' needs forage data and a month; "
                      "falling back to suitability colours.")
        color_by = "suitability"

    def color_score(loc_id, suit):
        if color_by == "suitability":
            return suit
        if color_by == "forage" and loc_id in forage_wide.index and month in forage_wide.columns:
            return forage_wide.at[loc_id, month]
        return suit

    center = [df["latitude"].mean(), df["longitude"].mean()]
    fmap = folium.Map(location=center, zoom_start=11, tiles=tiles, control_scale=True)

    # Optional local farmer operating radius (e.g., 15 km around home apiary)
    show_local_radius = (
        home_location is not None
        and local_radius_km is not None
        and float(local_radius_km) > 0
    )
    if show_local_radius:
        home_row = df.set_index("location_id").loc[home_location]
        local_layer = folium.FeatureGroup(
            name=f"Local farmer radius ({float(local_radius_km):.0f} km)",
            show=True,
        )
        folium.Circle(
            location=[home_row["latitude"], home_row["longitude"]],
            radius=float(local_radius_km) * 1000.0,
            color="#475569",
            weight=2,
            dash_array="3,6",
            fill=True,
            fill_color="#94a3b8",
            fill_opacity=0.06,
            interactive=False,
        ).add_to(local_layer)
        local_layer.add_to(fmap)

    # Optional illustrative bee-foraging radius around the selected candidate site
    show_foraging_circle = (
        selected_location is not None
        and foraging_radius_km is not None
        and float(foraging_radius_km) > 0
    )
    if show_foraging_circle:
        sel_row = df.set_index("location_id").loc[selected_location]
        radius_layer = folium.FeatureGroup(
            name=f"Illustrative foraging radius ({float(foraging_radius_km):.1f} km)",
            show=True,
        )
        folium.Circle(
            location=[sel_row["latitude"], sel_row["longitude"]],
            radius=float(foraging_radius_km) * 1000.0,
            color=FORAGING_RADIUS_COLOR,
            weight=2.5,
            dash_array="6,4",
            fill=True,
            fill_color=FORAGING_RADIUS_COLOR,
            fill_opacity=0.18,
            interactive=False,
        ).add_to(radius_layer)
        radius_layer.add_to(fmap)

    if not cmp_sch.empty:
        _draw_route(fmap, df, cmp_sch, name=compare_name, color=COMPARE_COLOR,
                    dashed=True, badges=False, initial_location=initial_location)
    if not sch.empty:
        _draw_route(fmap, df, sch, name=route_name, color=route_color,
                    initial_location=initial_location)

    loc_layer = folium.FeatureGroup(name="Candidate locations", show=True)
    route_ids = set(sch["location_id"])
    for _, row in df.iterrows():
        loc_id = row["location_id"]
        score = color_score(loc_id, row["suitability_score"])
        level = suitability_level(score)
        on_route = loc_id in route_ids
        is_selected = loc_id == selected_location
        radius = 8 if level == "N/A" else 7 + 10 * float(max(0.0, min(1.0, score)))
        frow = forage_wide.loc[loc_id] \
            if forage_wide is not None and loc_id in forage_wide.index else None
        visits = sch.loc[sch["location_id"] == loc_id, "month"].tolist()
        cvisits = cmp_sch.loc[cmp_sch["location_id"] == loc_id, "month"].tolist()

        site_type = str(row["site_type"]) if "site_type" in row.index and pd.notna(row["site_type"]) else None
        farmer_color_key = (
            str(row["farmer_color"]).strip().lower()
            if "farmer_color" in row.index and pd.notna(row["farmer_color"])
            else "green"
        )
        pin_meta = FARMER_PIN_COLORS.get(farmer_color_key, FARMER_PIN_COLORS["green"])

        tooltip = (f"{row['name']} ({loc_id})"
                   + (f" [{site_type}]" if site_type else "")
                   + f" — suitability {_fmt(row['suitability_score'])} "
                   + f"[{suitability_level(row['suitability_score'])}]")
        if month is not None and frow is not None and month in frow.index:
            tooltip += f" | forage {_month_label(month)}: {_fmt(frow[month])}"

        if is_selected:
            folium.CircleMarker(
                location=[row["latitude"], row["longitude"]],
                radius=radius + 8,
                color=SELECTED_COLOR,
                weight=3.5,
                fill=True,
                fill_color=SELECTED_COLOR,
                fill_opacity=0.16,
                tooltip=tooltip,
            ).add_to(loc_layer)

        if color_by == "farmer":
            icon_name = "home" if site_type == "Apiary Farm" else "flag"
            folium.Marker(
                location=[row["latitude"], row["longitude"]],
                icon=folium.Icon(color=pin_meta["folium"], icon=icon_name, prefix="fa"),
                tooltip=tooltip,
                popup=folium.Popup(_popup_html(row, frow, month, visits, cvisits), max_width=320),
            ).add_to(loc_layer)
        else:
            folium.CircleMarker(
                location=[row["latitude"], row["longitude"]],
                radius=radius,
                color=SELECTED_COLOR if is_selected else ("#111" if on_route else "#444"),
                weight=3.5 if is_selected else (3 if on_route else 1.5),
                fill=True, fill_color=LEVEL_COLORS[level], fill_opacity=0.90,
                tooltip=tooltip,
                popup=folium.Popup(_popup_html(row, frow, month, visits, cvisits), max_width=320),
            ).add_to(loc_layer)

        tag_prefix = "🏠 " if site_type == "Apiary Farm" else ("📍 " if site_type == "Relocatable Spot" else "")
        label_bg = SELECTED_COLOR if is_selected else "rgba(255,255,255,0.92)"
        label_fg = "#ffffff" if is_selected else "#1e293b"
        label_border = SELECTED_COLOR if is_selected else "#94a3b8"
        folium.map.Marker(
            [row["latitude"], row["longitude"]],
            tooltip=tooltip,
            icon=folium.DivIcon(
                icon_size=(160, 22), icon_anchor=(-14, 10),
                html=(
                    f"<div style='display:inline-block;background:{label_bg};color:{label_fg};"
                    f"border:1px solid {label_border};border-radius:10px;padding:1px 7px;"
                    f"font:bold 11px Arial,sans-serif;white-space:nowrap;"
                    f"box-shadow:0 1px 3px rgba(0,0,0,0.18)'>{tag_prefix}{_esc(loc_id)}</div>"
                ),
            ),
        ).add_to(loc_layer)
    loc_layer.add_to(fmap)

    # Render user-created & neighboring farmer pins (Green / Blue / Red)
    has_custom_pins = bool(custom_spots)
    if custom_spots:
        custom_layer = folium.FeatureGroup(name="Farmer pins", show=True)
        for spot in custom_spots:
            c_key = str(spot.get("farmer_color", "blue")).strip().lower()
            pin_meta = FARMER_PIN_COLORS.get(c_key, FARMER_PIN_COLORS["blue"])
            s_type = str(spot.get("site_type", "Relocatable Location"))
            s_name = str(spot.get("name", spot.get("spot_id", "Custom Spot")))
            s_id = str(spot.get("spot_id", "PIN"))
            s_lat = float(spot["latitude"])
            s_lon = float(spot["longitude"])
            is_apiary = "apiary" in s_type.lower()
            icon_name = "home" if is_apiary else "flag"
            tag_icon = "🏠" if is_apiary else "🚩"
            dist_txt = (
                f"<br><span style='color:#555'>Distance from Home: {float(spot['distance_from_home_km']):.2f} km</span>"
                if spot.get("distance_from_home_km") is not None
                else ""
            )
            popup_html = (
                "<div style='font-family:Arial,sans-serif;font-size:12px;min-width:190px'>"
                f"<b style='font-size:13px'>{_esc(s_name)}</b><br>"
                f"<span style='background:{pin_meta['hex']};color:#fff;padding:1px 6px;"
                f"border-radius:8px;font-size:11px'>{_esc(pin_meta['label'])}</span> "
                f"<span style='background:#334155;color:#fff;padding:1px 6px;"
                f"border-radius:8px;font-size:11px'>{_esc(s_type)}</span><br>"
                f"<span style='color:#555'>ID: {_esc(s_id)}</span><br>"
                f"<span style='color:#555'>Lat/Lon: {s_lat:.4f}, {s_lon:.4f}</span>"
                f"{dist_txt}</div>"
            )
            spot_tooltip = f"{s_name} ({s_id}) — {s_type} | {pin_meta['label']}"
            folium.Marker(
                location=[s_lat, s_lon],
                icon=folium.Icon(color=pin_meta["folium"], icon=icon_name, prefix="fa"),
                tooltip=spot_tooltip,
                popup=folium.Popup(popup_html, max_width=280),
            ).add_to(custom_layer)
            folium.map.Marker(
                [s_lat, s_lon],
                tooltip=spot_tooltip,
                icon=folium.DivIcon(
                    icon_size=(165, 22), icon_anchor=(-14, 10),
                    html=(
                        f"<div style='display:inline-block;background:rgba(255,255,255,0.93);"
                        f"color:{pin_meta['hex']};border:1.5px solid {pin_meta['hex']};"
                        f"border-radius:10px;padding:1px 7px;font:bold 11px Arial,sans-serif;"
                        f"white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,0.18)'>"
                        f"{tag_icon} {_esc(s_name)}</div>"
                    ),
                ),
            ).add_to(custom_layer)
        custom_layer.add_to(fmap)

    # Temporary preview marker when clicking on map to place a new spot
    if draft_spot is not None:
        d_lat, d_lon = float(draft_spot[0]), float(draft_spot[1])
        folium.CircleMarker(
            location=[d_lat, d_lon],
            radius=9,
            color="#7c3aed",
            weight=3,
            dash_array="4,3",
            fill=True,
            fill_color="#a78bfa",
            fill_opacity=0.45,
            tooltip=f"Draft new spot ({d_lat:.4f}, {d_lon:.4f}) — click 'Add Spot to Map' to save",
        ).add_to(fmap)

    has_current = False
    if month is not None and not sch.empty:
        here = sch.loc[sch["month"] == month, "location_id"]
        if not here.empty:
            has_current = True
            r = df.set_index("location_id").loc[here.iloc[0]]
            ring_radius = 1200 if show_local_radius else 9000
            folium.Circle(
                [r["latitude"], r["longitude"]], radius=ring_radius, color=CURRENT_COLOR,
                weight=4, fill=False, dash_array="6,4",
                interactive=False,
            ).add_to(fmap)

    folium.LayerControl(collapsed=True).add_to(fmap)
    if show_legend:
        fmap.get_root().html.add_child(folium.Element(_legend_html(
            color_by, month, not sch.empty, not cmp_sch.empty, has_current, sample,
            has_selected=selected_location is not None,
            foraging_radius_km=float(foraging_radius_km) if show_foraging_circle else None,
            route_name=route_name,
            route_color=route_color,
            compare_name=compare_name,
            has_farmer_pins=has_custom_pins or color_by == "farmer",
            local_radius_km=float(local_radius_km) if show_local_radius else None)))

    all_lats = df["latitude"].tolist()
    all_lons = df["longitude"].tolist()
    if custom_spots:
        all_lats.extend(float(s["latitude"]) for s in custom_spots)
        all_lons.extend(float(s["longitude"]) for s in custom_spots)
    sw = [min(all_lats), min(all_lons)]
    ne = [max(all_lats), max(all_lons)]
    if sw != ne:
        fmap.fit_bounds([sw, ne], padding=(45, 45))
    return fmap


def _draw_route(fmap, df, sch, name, color, dashed=False, badges=True,
                initial_location: Optional[str] = None) -> None:
    """Draw a schedule exactly as given. Consecutive months at the same location
    are a 'stay', not a move, so they produce no line segment."""
    coords = df.set_index("location_id")[["latitude", "longitude"]]
    layer = folium.FeatureGroup(name=name, show=True)
    stops = _stops(sch)

    # Build directed legs, including an optional Month-1 relocation from initial_location
    legs: list[tuple[str, str, str]] = []
    if initial_location and stops and initial_location != stops[0][0] and initial_location in coords.index:
        legs.append((
            initial_location,
            stops[0][0],
            f"{name} — initial move: {initial_location} → {stops[0][0]} "
            f"(Start → {_month_label(stops[0][1][0])})",
        ))
    for i in range(len(stops) - 1):
        a, b = stops[i][0], stops[i + 1][0]
        legs.append((
            a,
            b,
            f"{name} — move {i + 1}: {a} → {b} "
            f"({_month_label(stops[i][1][-1])} → {_month_label(stops[i + 1][1][0])})",
        ))

    for a, b, leg_tooltip in legs:
        p1 = coords.loc[a].tolist()
        p2 = coords.loc[b].tolist()
        folium.PolyLine(
            [p1, p2], color=color, weight=3 if dashed else 4, opacity=0.88,
            dash_array="8,6" if dashed else None,
            tooltip=leg_tooltip,
        ).add_to(layer)
        frac = 0.5 if dashed else 0.6   # offset arrows so two routes don't overlap exactly
        mid = [p1[0] + frac * (p2[0] - p1[0]), p1[1] + frac * (p2[1] - p1[1])]
        angle = _screen_angle(p1[0], p1[1], p2[0], p2[1])
        size = 14 if dashed else 18
        folium.map.Marker(
            mid,
            icon=folium.DivIcon(
                icon_size=(size, size), icon_anchor=(size // 2, size // 2),
                html=(f"<div style='width:{size}px;height:{size}px;transform:rotate({angle:.1f}deg);"
                      f"display:flex;align-items:center;justify-content:center'>"
                      f"<div style='width:0;height:0;border-left:{size // 2 - 1}px solid transparent;"
                      f"border-right:{size // 2 - 1}px solid transparent;"
                      f"border-bottom:{size - 2}px solid {color}'></div></div>")),
        ).add_to(layer)

    if badges:
        per_loc: dict = {}
        if initial_location and stops and initial_location != stops[0][0] and initial_location in coords.index:
            per_loc.setdefault(initial_location, []).append(("Start", None))
        for n, (loc, months) in enumerate(stops, start=1):
            per_loc.setdefault(loc, []).append((str(n), months))
        for loc, entries in per_loc.items():
            lat, lon = coords.loc[loc].tolist()
            label = ",".join(tag for tag, _ in entries)
            detail_parts = []
            for tag, ms in entries:
                if ms is None:
                    detail_parts.append("initial starting site")
                else:
                    detail_parts.append(
                        f"stop {tag}: {_month_label(ms[0])}"
                        + (f"–{_month_label(ms[-1])}" if len(ms) > 1 else "")
                    )
            detail = "; ".join(detail_parts)
            folium.map.Marker(
                [lat, lon], tooltip=f"{loc} — {detail}",
                icon=folium.DivIcon(
                    icon_size=(34, 18), icon_anchor=(17, 30),
                    html=f"<div style='background:{color};color:#fff;font:bold 11px Arial;"
                         f"border-radius:9px;padding:1px 6px;text-align:center;"
                         f"white-space:nowrap;display:inline-block'>{label}</div>"),
            ).add_to(layer)
    layer.add_to(fmap)


def route_summary(locations: pd.DataFrame, schedule) -> pd.DataFrame:
    """Table of a schedule with names, for showing beside the map.
    (Display only — no distances or optimisation are computed here.)"""
    df = validate_locations(locations)
    sch = _normalise_schedule(schedule, df["location_id"])
    out = sch.merge(df[["location_id", "name"]], on="location_id", how="left")
    out["month_name"] = out["month"].map(_month_label)
    prev = out["location_id"].shift()
    out["action"] = ["Start" if i == 0 else ("Stay" if loc == p else "Move")
                     for i, (loc, p) in enumerate(zip(out["location_id"], prev))]
    return out[["month", "month_name", "location_id", "name", "action"]]


# ----------------------------------------------------------------------------
# Streamlit integration
# ----------------------------------------------------------------------------
def extract_clicked_location(map_state: Optional[dict], locations: pd.DataFrame) -> Optional[str]:
    """Resolve a clicked Folium map object back to a candidate ``location_id``.

    Checks ``last_object_clicked_tooltip`` first (ignoring route line tooltips),
    then falls back to matching ``last_object_clicked`` coordinates against
    candidate locations within a small geographic tolerance.
    """
    if not isinstance(map_state, dict) or locations is None or locations.empty:
        return None

    df = validate_locations(locations)
    valid_ids = df["location_id"].tolist()

    tooltip = map_state.get("last_object_clicked_tooltip")
    if isinstance(tooltip, str) and tooltip.strip():
        is_route_line = (" — move " in tooltip) or (" — initial move:" in tooltip)
        if not is_route_line:
            for loc_id in valid_ids:
                if f"({loc_id})" in tooltip or tooltip.startswith(f"{loc_id} —"):
                    return loc_id

    clicked = map_state.get("last_object_clicked")
    if isinstance(clicked, dict) and clicked.get("lat") is not None and clicked.get("lng") is not None:
        click_lat = float(clicked["lat"])
        click_lng = float(clicked["lng"])
        best_id: Optional[str] = None
        best_dist_sq = float("inf")
        for _, row in df.iterrows():
            d_sq = (float(row["latitude"]) - click_lat) ** 2 + (float(row["longitude"]) - click_lng) ** 2
            if d_sq < best_dist_sq:
                best_dist_sq = d_sq
                best_id = str(row["location_id"])
        # Match within ~0.15 degrees (~16 km) so clicking a marker or halo reliably selects it
        if best_id is not None and best_dist_sq <= 0.15 ** 2:
            return best_id

    return None


def render_map(locations: pd.DataFrame, suitability=None, schedule=None,
               forage=None, month=None, show_route=True, compare_schedule=None,
               color_by="suitability", sample=False,
               height: int = 550, key: Optional[str] = None,
               tiles: str = "OpenStreetMap",
               selected_location: Optional[str] = None,
               foraging_radius_km: Optional[float] = None,
               initial_location: Optional[str] = None,
               route_name: str = "Optimized route",
               route_color: str = ROUTE_COLOR,
               compare_name: str = "Baseline route",
               custom_spots: Optional[list[dict]] = None,
               draft_spot: Optional[tuple[float, float]] = None,
               local_radius_km: Optional[float] = None,
               home_location: Optional[str] = None,
               show_legend: bool = True):
    """Display the map inside a Streamlit app. Uses streamlit-folium if
    installed (returns click info), otherwise falls back to static HTML."""
    import streamlit as st

    fmap = build_map(
        locations, suitability=suitability, schedule=schedule,
        forage=forage, month=month, show_route=show_route,
        compare_schedule=compare_schedule, color_by=color_by, sample=sample,
        tiles=tiles, selected_location=selected_location,
        foraging_radius_km=foraging_radius_km, initial_location=initial_location,
        route_name=route_name, route_color=route_color, compare_name=compare_name,
        custom_spots=custom_spots, draft_spot=draft_spot,
        local_radius_km=local_radius_km, home_location=home_location,
        show_legend=show_legend,
    )
    try:
        from streamlit_folium import st_folium
        return st_folium(
            fmap,
            height=height,
            use_container_width=True,
            key=key,
            returned_objects=["last_clicked", "last_object_clicked", "last_object_clicked_tooltip"],
        )
    except ImportError:
        import streamlit.components.v1 as components
        components.html(fmap.get_root().render(), height=height)
        return None


def render_map_section(locations: pd.DataFrame, suitability=None, schedule=None,
                       forage=None, compare_schedule=None, sample=False,
                       key: str = "apiary_map", height: int = 580):
    """Complete map section for app.py: controls + map + legend + route table.
    Everything except `locations` is optional; controls appear only when the
    relevant data is given. Errors are shown in the app instead of crashing it."""
    import streamlit as st

    try:
        has_forage = forage is not None and len(forage) > 0
        has_route = schedule is not None
        has_cmp = compare_schedule is not None

        c1, c2, c3, c4 = st.columns([2, 1.3, 1, 1])
        month = c1.select_slider("Month", options=list(range(1, 13)), value=1,
                                 format_func=lambda m: MONTH_NAMES[m - 1],
                                 key=f"{key}_month")
        color_by = c2.radio("Colour markers by",
                            ["suitability", "forage"] if has_forage else ["suitability"],
                            format_func=lambda s: "Suitability" if s == "suitability"
                            else "Forage (selected month)",
                            key=f"{key}_color", horizontal=False)
        show_route = c3.checkbox("Optimized route", value=has_route, disabled=not has_route,
                                 key=f"{key}_route")
        show_cmp = c4.checkbox("Baseline route", value=False, disabled=not has_cmp,
                               key=f"{key}_cmp")

        if sample:
            st.caption(":red[Some data shown is SAMPLE / SIMULATED and is not field-measured.]")

        col_map, col_side = st.columns([3, 1])
        with col_map:
            clicked = render_map(
                locations, suitability=suitability,
                schedule=schedule if show_route else None,
                compare_schedule=compare_schedule if (show_cmp and has_cmp) else None,
                forage=forage, month=month, show_route=True, color_by=color_by,
                sample=sample, height=height, key=key)
        with col_side:
            label = "Suitability" if color_by == "suitability" else \
                f"Forage in {MONTH_NAMES[month - 1]}"
            st.markdown(
                f"**{label}**\n"
                f"- 🟢 High ≥ {HIGH_THRESHOLD}\n"
                f"- 🟡 Medium {MEDIUM_THRESHOLD} – {HIGH_THRESHOLD}\n"
                f"- 🔴 Low < {MEDIUM_THRESHOLD}\n"
                f"- ⚪ No score\n\nMarker size grows with the score. "
                f"Click a marker for details.")
            if clicked and clicked.get("last_object_clicked_tooltip"):
                st.info(clicked["last_object_clicked_tooltip"])
            if has_route and show_route:
                sch = _normalise_schedule(schedule, validate_locations(locations)["location_id"])
                here = sch.loc[sch["month"] == month, "location_id"]
                if not here.empty:
                    st.success(f"{MONTH_NAMES[month - 1]}: colonies at **{here.iloc[0]}**")
                st.markdown("**Optimized route**")
                st.dataframe(route_summary(locations, schedule), hide_index=True,
                             width="stretch", height=300)
            if has_cmp and show_cmp:
                st.markdown(f"**Baseline route** (dashed orange)")
                st.dataframe(route_summary(locations, compare_schedule), hide_index=True,
                             width="stretch", height=300)
        return clicked
    except ValueError as e:
        st.error(f"Map could not be drawn — data problem: {e}")
        return None


def save_map_html(path: str = "assets/map_preview.html", **kwargs) -> str:
    """Save a standalone HTML version of the map (for the report/demo)."""
    import os
    locations = kwargs.pop("locations", None)
    if locations is None:
        locations = sample_locations()
        kwargs.setdefault("schedule", sample_schedule())
        kwargs.setdefault("forage", sample_forage())
        kwargs.setdefault("sample", True)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    build_map(locations, **kwargs).save(path)
    return path


if __name__ == "__main__":
    print("Saved:", save_map_html(month=4))
    print("Saved:", save_map_html("assets/map_preview_compare.html", month=4,
                                  compare_schedule=sample_baseline_schedule()))
    print("Saved:", save_map_html("assets/map_preview_forage.html", month=4,
                                  color_by="forage"))
