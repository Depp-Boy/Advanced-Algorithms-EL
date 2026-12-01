# Map module (`map_view.py`) — Jnanesh

Interactive map for **Apiculture Location and Seasonal Planning**.
This module **only displays** results. It does **not** calculate suitability
(Mansi, `suitability.py`) or migration routes (Arya, `optimizer.py`; Surya, `baseline.py`).

**Library choice:** I chose **Folium** (Python wrapper for Leaflet maps) with
**streamlit-folium**. It's the easiest option for this project: you get clickable popups,
route lines, layer toggles and a legend in a few lines of Python. It can also export a
standalone HTML file for the report. Plotly maps were the alternative, but they make
custom popups and arrowed routes harder.

## Files I own

| File | Purpose |
|---|---|
| `map_view.py` | Reusable map module (the deliverable) |
| `tests/test_map_view.py` | 19 checks, including end-to-end Streamlit integration and the repo's real data files: `python -m unittest tests.test_map_view -v` |
| `docs/map_view.md` | This document |
| `assets/map_preview*.html` | Static maps for the report/demo (`python map_view.py`) |

---

## For the integrator (app.py): one function call

```python
import map_view as mv
import suitability                                                # Mansi

locations = mv.load_locations("data/locations.csv")
scores    = suitability.calculate_suitability(locations)          # Mansi: DataFrame location_id, suitability_score
forage    = mv.load_forage("data/flowering_calendar.csv")         # Abhigna
schedule  = mv.load_schedule("results/optimized_schedule.csv")    # Arya
baseline  = mv.load_schedule("results/baseline_schedule.csv")     # Surya (optional)

st.header("Apiary locations and migration route")
mv.render_map_section(locations, suitability=scores, forage=forage,
                      schedule=schedule, compare_schedule=baseline)
```

`render_map_section` draws everything: a month slider, a choice to colour markers by
suitability or forage, toggles for the optimized and baseline routes, the map, the
legend, the location the colonies occupy in the chosen month, and the route tables.

- **Optional data:** only `locations` is required. A control is hidden or disabled when
  its data isn't passed.
- **Bad data:** it shows a red error in the app instead of crashing.

Lower-level options:
- `mv.render_map(...)` gives just the map.
- `mv.build_map(...)` returns a `folium.Map`, with no Streamlit needed.

Run Streamlit **from the project folder** so `data/` and `results/` resolve.

## Expected inputs

| Argument | Format | Required |
|---|---|---|
| `locations` | `location_id, name, latitude, longitude` (+ optional `climate_score, landcover_score, accessibility_score, suitability_score`) | **yes** |
| `suitability` | dict `{"L1": 0.82}` · Series indexed by id · DataFrame `location_id, suitability_score` · list in the same row order. **0–1 scale.** Overrides the column. | no |
| `schedule` | DataFrame `month, location_id` (1 row per month, **rows in visiting order**; a `step` column is used if present) · or a list of ids | no |
| `compare_schedule` | Same format as `schedule`. Shown as a dashed orange "Baseline route". | no |
| `forage` | `location_id, month, forage_score` (Abhigna's long format) | no |
| `month` | 1–12 or `"Apr"`/`"April"` | no |
| `color_by` | `"suitability"` (default) or `"forage"` (score for the selected month) | no |

### Tolerance for format differences between teammates
- **Column names:** variants are renamed automatically, case and spaces ignored. For
  example `lat/lng/lon`, `Location_ID`, `id`, `Location Name`, `Suitability`, `score`,
  `Month`, `location`.
- **Months:** `1`, `"1"`, `"Jan"` and `"January"` are all accepted.
- **Missing `name`:** the `location_id` is used instead.

### Clear errors (instead of a wrong map)
- Required columns missing (the message lists the columns it found).
- Duplicate `location_id`.
- Coordinates that aren't numbers or are out of range.
- The schedule refers to an id that isn't in `locations.csv`.
- The schedule has a month outside 1–12.

### Warnings
- Suitability above 1.0 (not normalised).
- A location with no suitability score (shown grey).
- Latitude and longitude look swapped.
- Unrecognised months in the forage file.

## Visual encoding

| Score (suitability, or forage when "colour by forage") | Level | Colour |
|---|---|---|
| ≥ 0.70 | High | green `#1a9850` |
| 0.40 – 0.70 | Medium | yellow `#f1c40f` |
| < 0.40 | Low | red `#d73027` |
| missing | N/A | grey `#7f7f7f` |

- **Marker size** grows with the score, so the levels can still be told apart
  without relying on colour.
- **Hover:** name, ID, suitability, and the forage score for the selected month.
- **Click popup:**
  - name, ID and coordinates
  - suitability badge plus the climate, land-cover and accessibility scores
  - a 12-month forage strip, with the selected month outlined
  - the months this location appears on the optimized and baseline routes
- **Optimized route:**
  - Solid blue line with arrowheads, in visiting order.
  - Consecutive months at one place count as a single *stay* and draw no line.
  - Blue badges give the stop order, so a location visited twice shows e.g. `1,6`.
  - Locations on the route get a thick black outline.
- **Baseline route:** dashed orange line, for visual comparison with Surya's Greedy output.
- **Selected month:** a dashed purple ring marks where the optimized schedule
  keeps the colonies that month.
- **Map furniture:**
  - Layer control (top-right) toggles the location and route layers.
  - Legend at the bottom-left.
  - Scale bar.
  - A red **SAMPLE / SIMULATED DATA** label whenever sample data is shown.
- **Thresholds** are the constants `HIGH_THRESHOLD` and `MEDIUM_THRESHOLD` at the top of `map_view.py`.

> Route lines are **straight lines between stops for display only**. They are not road
> paths, and the map computes no distances. Routes are drawn exactly as the optimizer
> and baseline provide them.

## Sample data
- **Simulated values:** `sample_locations()`, `sample_schedule()`,
  `sample_baseline_schedule()` and `sample_forage()` return simulated data, used only to
  build and test the map before the real data existed.
- **Placeholder suitability:** the sample `suitability_score` is a placeholder
  equal-weight average, **not** Mansi's model.
- **Real data:** `app.py` passes the real files from `data/` and `results/`; sample data
  is never used unless explicitly called.

## Tile background needs internet
The background map tiles come from OpenStreetMap. Before the demo, check that the
presentation laptop is online. Without internet, the markers and routes still draw, but
the background will be blank.

---

## Day-by-day status (Jnanesh)

| Day | Task | Status |
|---|---|---|
| 1 | Basic map with sample coordinates, working on its own | Done |
| 1 | Commit first version, share function name and inputs | Done; commit it in the team repo |
| 2 | Integrate actual location data | Ready. Tested with realistic team-format files (end-to-end test). Run again once Mansi's real CSV arrives. |
| 2 | Suitability-based marker colours | Done |
| 2 | Migration route from Arya's schedule | Done (+ optional baseline overlay for Surya's comparison) |
| 2 | Forage information in popups/filters | Done (popup strip + "colour by forage" + month slider) |
| 3 | Fix display and integration bugs | Arrow direction fixed; format tolerance and in-app error messages added. No new major features. |

### Day 3 checklist once the real files are in
1. `python -m unittest discover -s tests -v` (from `seasonal-apiary-planner/`) shows **OK**.
2. `streamlit run app.py` (Arya's app): the map shows real locations and no "SAMPLE" label.
3. There are no grey markers. If there are, Mansi's scores are missing for those IDs.
4. There's no "exceed 1.0" warning in the terminal. If there is, ask Mansi to normalise.
5. Each location sits in the right place on the map. Wrong places mean lat and lon are swapped or wrong.
6. Route arrows follow Arya's schedule order, and the route table matches `optimized_schedule.csv`.
7. Regenerate `assets/map_preview*.html` with real data for the report:
   `mv.save_map_html("assets/map_real.html", locations=..., suitability=..., schedule=..., forage=..., month=4)`

---

## Report text (map / visualization section)

> **Geospatial visualization.** Candidate apiary locations are shown on an interactive
> Leaflet map, built with the Folium library and embedded in the Streamlit application.
> Each location is drawn as a circle marker. The marker's colour gives the location's
> suitability level: high (≥ 0.70) is green, medium (0.40–0.70) is yellow and low
> (< 0.40) is red. The marker's radius grows with the score, so the levels can be told
> apart without relying on colour. Users can switch the colouring to show forage
> availability for a selected month, using the same thresholds. Clicking a marker shows
> its identifier, coordinates, component scores, and a twelve-month forage strip. The
> seasonal migration schedule produced by the optimizer is drawn as a directed route
> with numbered stops. The Greedy baseline schedule can be overlaid as a dashed line for
> visual comparison. A ring marks where the optimized schedule places the colonies in the
> selected month. The visualization module does not compute suitability or routes; it
> displays the outputs of the suitability and optimization modules exactly as they are
> given. Route segments are straight lines between locations and do not represent road
> paths.
