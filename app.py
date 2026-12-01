"""Seasonal Forage Calendar and Visualization — standalone Streamlit dashboard.

Run with:  streamlit run app.py

This app is an independent module for the team project "Apiculture Location and
Seasonal Planning". It reads the shared candidate locations (LOC_01 to LOC_04)
but does not import or depend on any other team member's code.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from forage import (
    CALENDAR_PATH,
    NECTAR_WEIGHT,
    POLLEN_WEIGHT,
    load_bee_flora,
    load_flowering_calendar,
    load_locations,
    month_name,
    validate_flowering_calendar,
)
from forage_view import (
    create_forage_heatmap,
    create_forage_trend_chart,
    get_location_extremes,
    get_monthly_forage_summary,
    render_forage_heatmap,
)

st.set_page_config(
    page_title="Seasonal Forage Calendar",
    page_icon="🐝",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_data():
    """Load the three datasets once per session."""

    return load_bee_flora(), load_locations(), load_flowering_calendar()


def months_as_text(value: str) -> str:
    """Turn ``"3,4,5"`` into ``"Mar, Apr, May"`` for display."""

    months = [int(part) for part in str(value).split(",") if part.strip()]
    return ", ".join(month_name(month) for month in sorted(months))


flora, locations, calendar = load_data()
validation_issues = validate_flowering_calendar(calendar, locations=locations)

# ---------------------------------------------------------------------------
# 1. Title and introduction
# ---------------------------------------------------------------------------

st.title("🐝 Seasonal Forage Calendar and Visualization")
st.caption(
    "Candidate apiary locations in Karnataka · monthly nectar and pollen availability "
    "estimated from documented bee-flora flowering periods"
)

st.markdown(
    """
Beekeepers move colonies to follow flowering. This dashboard estimates **how much bee
forage is available in each month** at four candidate apiary locations in Karnataka, and
shows where the flowering gaps fall.

The calendar is built from a researched list of bee-forage plants. Each plant contributes
to a location only when it grows in that location's agro-climatic zone *and* is documented
as flowering in that month. The result is a score between **0 and 1** for every location
and month.
"""
)

if validation_issues:
    st.error(
        "The forage calendar failed validation and the scores below should not be trusted:\n\n"
        + "\n".join(f"- {issue}" for issue in validation_issues)
    )

# ---------------------------------------------------------------------------
# 2. What the forage score means
# ---------------------------------------------------------------------------

st.divider()
st.subheader("2. What the forage score means")

score_col, gap_col, caution_col = st.columns(3)
with score_col:
    st.markdown(
        """
**A relative index, not a measurement**

Scores are scaled so the best location-month in this study equals 1.00.
A score of 0.50 means half the forage of that peak month — not half a
kilogram of honey.
"""
    )
with gap_col:
    st.markdown(
        """
**A dearth indicator**

Low scores mark months when little is documented as flowering. These are
the months when a colony would need supplementary feed or would be moved.
"""
    )
with caution_col:
    st.markdown(
        """
**Not a honey-yield forecast**

Forage availability is one input to colony performance. Weather, colony
strength, water, pesticides and beekeeper management all matter too.
"""
    )

# ---------------------------------------------------------------------------
# 3. Forage heatmap for all locations
# ---------------------------------------------------------------------------

st.divider()
st.subheader("3. Forage availability heatmap (all locations)")

st.markdown(
    "Each row is a candidate apiary location and each column is a month. "
    "Darker green means more documented forage. Hover over a cell for the exact score."
)

heatmap_figure = create_forage_heatmap(calendar, locations)
render_forage_heatmap(heatmap_figure)

# ---------------------------------------------------------------------------
# 4. Location selector
# ---------------------------------------------------------------------------

st.divider()
st.subheader("4. Select a candidate location")

location_labels = {
    row.location_id: f"{row.location_id} — {row.name}" for row in locations.itertuples()
}
selected_location = st.selectbox(
    "Candidate apiary location",
    options=list(location_labels),
    format_func=lambda location_id: location_labels[location_id],
    help="Choose one of the four candidate locations. Their IDs are shared with the rest of the project.",
)

selected_row = locations.loc[locations["location_id"] == selected_location].iloc[0]
detail_a, detail_b, detail_c, detail_d = st.columns(4)
detail_a.metric("District", selected_row["district"])
detail_b.metric("Agro-climatic zone", f"Zone {selected_row['agro_climatic_zone']}")
detail_c.metric("Latitude", f"{selected_row['latitude']:.2f}° N")
detail_d.metric("Longitude", f"{selected_row['longitude']:.2f}° E")

st.caption(selected_row["notes"])

# ---------------------------------------------------------------------------
# 5. Monthly forage trend for the selected location
# ---------------------------------------------------------------------------

st.divider()
st.subheader("5. Monthly forage trend for the selected location")

trend_figure = create_forage_trend_chart(calendar, selected_location, locations)
st.plotly_chart(trend_figure, use_container_width=True)

# ---------------------------------------------------------------------------
# 6. Monthly average summary
# ---------------------------------------------------------------------------

st.divider()
st.subheader("6. Monthly average forage across all locations")

summary = get_monthly_forage_summary(calendar)
st.markdown(
    "Averages over the four candidate locations. The availability level is a plain-language "
    "label for the average score (High ≥ 0.75, Moderate ≥ 0.50, Low ≥ 0.25, Very low below 0.25)."
)

st.dataframe(
    summary.rename(
        columns={
            "month_name": "Month",
            "average_score": "Average score",
            "lowest_score": "Lowest location score",
            "highest_score": "Highest location score",
            "availability_level": "Availability level",
        }
    ).drop(columns=["month"]),
    use_container_width=True,
    hide_index=True,
)

# ---------------------------------------------------------------------------
# 7. Highest and lowest months for the selected location
# ---------------------------------------------------------------------------

st.divider()
st.subheader("7. Best and weakest months at this location")

extremes = get_location_extremes(calendar, selected_location)

best_col, worst_col, mean_col = st.columns(3)
best_col.metric(
    "Strongest forage month",
    extremes["highest_month_name"],
    f"score {extremes['highest_score']:.3f}",
)
worst_col.metric(
    "Weakest forage month",
    extremes["lowest_month_name"],
    f"score {extremes['lowest_score']:.3f}",
    delta_color="inverse",
)
mean_col.metric("Average over the year", f"{extremes['annual_mean']:.3f}")

st.info(
    f"At **{selected_row['name']}**, forage is strongest in **{extremes['highest_month_name']}** "
    f"and weakest in **{extremes['lowest_month_name']}**. The gap between these months is the "
    "window in which a colony would most likely need feeding or relocation."
)

# ---------------------------------------------------------------------------
# 8. Bee flora species information
# ---------------------------------------------------------------------------

st.divider()
st.subheader("8. Bee-flora species included at this location")

zone = str(selected_row["agro_climatic_zone"])
zone_flora = flora[
    flora["agro_climatic_zones"].apply(
        lambda value: zone in [part.strip() for part in str(value).split("|")]
    )
].copy()

st.markdown(
    f"{len(zone_flora)} of the {len(flora)} researched species are recorded for Zone {zone}. "
    "Nectar and pollen availability are 0–1 values converted from documented field ratings."
)

species_table = zone_flora[
    [
        "common_name",
        "scientific_name",
        "plant_category",
        "flowering_months",
        "nectar_availability",
        "pollen_availability",
        "data_confidence",
        "source",
    ]
].copy()
species_table["flowering_months"] = species_table["flowering_months"].apply(months_as_text)
species_table = species_table.rename(
    columns={
        "common_name": "Common name",
        "scientific_name": "Scientific name",
        "plant_category": "Category",
        "flowering_months": "Flowering months",
        "nectar_availability": "Nectar",
        "pollen_availability": "Pollen",
        "data_confidence": "Data confidence",
        "source": "Source",
    }
)

st.dataframe(species_table, use_container_width=True, hide_index=True)

with st.expander("Research sources and URLs"):
    sources = (
        flora[["source", "source_url"]]
        .drop_duplicates()
        .sort_values("source")
        .itertuples(index=False)
    )
    for source in sources:
        st.markdown(f"- {source.source} — <{source.source_url}>")

# ---------------------------------------------------------------------------
# 9. Scoring methodology
# ---------------------------------------------------------------------------

st.divider()
st.subheader("9. Scoring methodology")

st.markdown(
    f"""
For every plant *p* and month *m* in which it flowers:

```
plant_value(p) = geo_relevance(p) × relative_importance(p)
                 × ({NECTAR_WEIGHT:.1f} × nectar(p) + {POLLEN_WEIGHT:.1f} × pollen(p))
                 × 1 / sqrt(number_of_flowering_months(p))
```

For every location *l* and month *m*:

```
raw_score(l, m) = Σ plant_value(p)      for plants that occur in the location's zone
                                        and flower in month m
forage_score(l, m) = raw_score(l, m) / max(raw_score over all locations and months)
```

**Why these terms?**

- **Nectar and pollen weights (0.6 / 0.4).** Nectar is the colony's carbohydrate supply
  and the larger forage reward; pollen supplies protein and is still required for brood.
- **`1 / sqrt(duration)`.** A plant flowering for twelve months would otherwise add its
  full value to every month. The square root softens the penalty so year-round sources
  such as coconut still contribute, without swamping short, intense blooms such as coffee.
- **Agro-climatic zone match.** A plant only counts at a location where the zone is listed
  for it. This is the geographical filter that keeps a coffee species out of the Mysuru
  dry-zone score.
- **Global maximum normalisation.** Dividing by the single best location-month keeps the
  four locations comparable with each other, which is what a migration decision needs.
"""
)

with st.expander("Weights and constants used in code"):
    st.markdown(
        f"""
| Constant | Value | Meaning |
|---|---|---|
| `NECTAR_WEIGHT` | {NECTAR_WEIGHT} | Weight of nectar availability |
| `POLLEN_WEIGHT` | {POLLEN_WEIGHT} | Weight of pollen availability |
| `SCORE_DECIMALS` | 4 | Rounding applied to stored scores |
| Normalisation | global maximum | Best location-month is 1.00 |
| Duration penalty | `1 / sqrt(months)` | Limits dominance of long bloomers |
"""
    )

# ---------------------------------------------------------------------------
# 10. Assumptions and limitations
# ---------------------------------------------------------------------------

st.divider()
st.subheader("10. Assumptions and limitations")

st.markdown(
    """
**What this module assumes**

1. A plant listed for an agro-climatic zone is present somewhere in that zone. It is not
   a field survey of the exact apiary surroundings.
2. Flowering months come from published studies, mostly in Kodagu and northern Karnataka.
   Flowering shifts with rainfall, irrigation, altitude and variety, so the months are
   indicative rather than exact.
3. Documented nectar/pollen ratings are ordinal (for example P2N1). They are converted to
   0–1 values by a fixed mapping, which is itself an analyst judgement.
4. Forage scores are **estimates**. They describe relative seasonal availability, not the
   kilograms of honey a colony would produce.

**What this module does not do**

- It does not model colony strength, queen laying, disease, pesticides, water or weather.
- It does not replace field observation. Flowering should be confirmed locally before a
  colony is moved.
- It does not decide where to place an apiary. Suitability ranking, migration optimisation
  and the final application are separate parts of the team project.

**Known data gaps**

- The August–September sunflower window and the January–February coriander window are
  derived from sowing calendars and crop duration, and are labelled `estimated`.
- No systematic bee-flora survey exists for the four exact coordinates.
- Only 15 species are included. Richer local flora — weeds, avenue trees, vegetable crops —
  would raise the off-season scores.
"""
)

st.divider()
st.caption(
    f"Data files: data/bee_flora.csv · data/locations.csv · {CALENDAR_PATH.name} · "
    "Scores are model estimates for planning, not validated field measurements."
)
