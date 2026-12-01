# Seasonal Forage Calendar and Visualization

An independently executable module for the team project **Apiculture Location and Seasonal
Planning**. It estimates how much bee forage (nectar and pollen) is available in each month at
four candidate apiary locations in Karnataka, and visualises the result as an interactive
heatmap and monthly trend chart.

**Forage score ≠ honey yield.** The scores measure relative seasonal forage availability. They
are model estimates for planning, not field measurements and not a production forecast.

---

## Overview

Beekeepers move colonies to follow flowering, and colonies that stay put need supplementary
feed when nothing is in bloom. This module answers two planning questions:

1. **When** is forage abundant or scarce at each candidate location?
2. **Which months** are the dearth periods that a migration or feeding plan must cover?

The calendar is built bottom-up from a researched list of bee-forage plants. A plant contributes
to a location only when:

- the location's **agro-climatic zone** is listed for that plant (it grows there), and
- the plant is **documented as flowering** in that month.

Each location-month score is then normalised to the shared **0–1** range.

This module is self-contained. It uses the four team location IDs (`LOC_01`–`LOC_04`) and the
shared calendar schema, but does not import or depend on any other member's code.

---

## Features

- **Researched bee-flora dataset** — 15 species with scientific names, families, plant
  categories, flowering months, nectar/pollen availability, agro-climatic zones, sources and
  URLs. Documented and estimated records are explicitly separated.
- **Transparent scoring** — a short, readable formula with no hidden steps; every score can be
  traced back to plant records.
- **Reusable scoring code** (`forage.py`) — loading, validation, monthly scoring, normalisation
  and calendar generation as small functions.
- **Interactive Plotly heatmap** (`forage_view.py`) — locations × months, hover detail, readable
  colour scale.
- **Standalone Streamlit dashboard** (`app.py`) — ten numbered sections from introduction to
  limitations, with a location selector and monthly trend chart.
- **Validation and tests** — 47 passing tests covering schema, ranges, duplicates, missing
  months and heatmap data preparation.

---

## Technology stack

| Purpose | Tool |
|---|---|
| Data handling | Python 3.11, pandas, NumPy |
| Visualisation | Plotly |
| Dashboard | Streamlit |
| Testing | pytest |

---

## Repository structure

```
.
├── app.py                        # Standalone Streamlit dashboard (10 sections)
├── forage.py                     # Loading, scoring, normalisation, validation
├── forage_view.py                # Plotly heatmap, trend chart, monthly summary
├── requirements.txt
├── README.md
├── .gitignore
├── data/
│   ├── bee_flora.csv             # Researched bee-forage plants
│   ├── locations.csv             # Four candidate apiary locations
│   └── flowering_calendar.csv    # location_id, month, forage_score
├── docs/
│   ├── BEE_FLORA_RESEARCH.md     # Species research and sources
│   └── FORAGE_METHODOLOGY.md     # Scoring method and worked example
└── tests/
    └── test_forage.py            # 47 tests
```

---

## Candidate locations

The four locations and their coordinates are taken from the team dataset so that results stay
consistent across modules. They are **provisional sample sites**, not field-validated apiaries.

| ID | Name | District | Agro-climatic zone | Latitude | Longitude |
|---|---|---|---|---|---|
| LOC_01 | Sample Site A (Kodagu Region) | Kodagu | 9 — Hilly | 12.4200 | 75.7400 |
| LOC_02 | Sample Site B (Chikkamagaluru Region) | Chikkamagaluru | 9 — Hilly | 13.3200 | 75.7700 |
| LOC_03 | Sample Site C (Shivamogga Region) | Shivamogga | 7 — Southern Transition | 13.9300 | 75.5700 |
| LOC_04 | Sample Site D (Mysuru Region) | Mysuru | 6 — Southern Dry | 12.3000 | 76.6400 |

`locations.csv` keeps the shared `location_id`, `name`, `latitude` and `longitude` columns
unchanged and adds district, agro-climatic zone and notes. Suitability component scores remain
the responsibility of the suitability module.

---

## Installation

```bash
python -m venv .venv
```

Windows (Git Bash or PowerShell):

```bash
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

macOS / Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Running the dashboard

```bash
streamlit run app.py
```

The app opens at <http://localhost:8501>. It is a standalone demo and is **not** the team's final
integrated application.

## Running the tests

```bash
python -m pytest tests/ -v
```

Current result: **47 passed**.

---

## Data format

### `data/bee_flora.csv`

One row per bee-forage plant.

| Column | Type | Meaning |
|---|---|---|
| `plant_id` | string | Unique ID, e.g. `PLANT_01` |
| `common_name` | string | Local or common English name |
| `scientific_name` | string | Botanical name |
| `family` | string | Plant family |
| `plant_category` | string | Tree, plantation crop, field crop, shade tree, spice crop |
| `flowering_months` | string | Comma-separated month numbers, e.g. `3,4,5` |
| `nectar_availability` | float 0–1 | Nectar value, converted from documented field ratings |
| `pollen_availability` | float 0–1 | Pollen value, converted from documented field ratings |
| `relative_importance` | float 0–1 | Overall value as a bee forage source |
| `geo_relevance` | float 0–1 | How prominent the plant is in the local landscape |
| `agro_climatic_zones` | string | Pipe-separated zones where the plant occurs, e.g. `9\|7` |
| `data_confidence` | `documented` / `estimated` | Whether months came from a study or were derived |
| `notes` | string | Evidence and caveats for the record |
| `source` | string | Short citation |
| `source_url` | string | Link to the source |

### `data/locations.csv`

`location_id, name, latitude, longitude, district, agro_climatic_zone, notes`

### `data/flowering_calendar.csv`

The shared schema, unchanged: `location_id, month, forage_score`. Exactly **12 rows per
location**, months 1–12, scores in **[0, 1]**.

Sample — the Kodagu site (`LOC_01`), where the March coffee/arecanut bloom is the annual peak
and the October–December window is the dearth period:

```csv
location_id,month,forage_score
LOC_01,1,0.2670
LOC_01,2,0.5513
LOC_01,3,1.0000
LOC_01,4,0.7109
LOC_01,5,0.3603
LOC_01,6,0.1921
LOC_01,7,0.1362
LOC_01,8,0.1362
LOC_01,9,0.0873
LOC_01,10,0.0873
LOC_01,11,0.0873
LOC_01,12,0.0873
```

Full calendar (48 rows):

| Location | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| LOC_01 | 0.267 | 0.551 | **1.000** | 0.711 | 0.360 | 0.192 | 0.136 | 0.136 | 0.087 | 0.087 | 0.087 | 0.087 |
| LOC_02 | 0.267 | 0.551 | **1.000** | 0.711 | 0.360 | 0.192 | 0.136 | 0.136 | 0.087 | 0.087 | 0.087 | 0.087 |
| LOC_03 | 0.240 | 0.524 | 0.911 | **0.755** | 0.356 | 0.143 | 0.087 | 0.165 | 0.165 | 0.087 | 0.087 | 0.087 |
| LOC_04 | 0.240 | 0.240 | 0.582 | **0.627** | 0.300 | 0.087 | 0.087 | 0.165 | 0.165 | 0.087 | 0.087 | 0.087 |

---

## Scoring methodology

Short version — the full derivation, rationale and a worked example are in
[`docs/FORAGE_METHODOLOGY.md`](docs/FORAGE_METHODOLOGY.md).

For each plant *p* that flowers in month *m*:

```
plant_value(p) = geo_relevance(p) × relative_importance(p)
                 × (0.6 × nectar(p) + 0.4 × pollen(p))
                 × 1 / sqrt(number_of_flowering_months(p))
```

For each location *l* and month *m*:

```
raw_score(l, m)     = Σ plant_value(p)   over plants present in l's zone that flower in m
forage_score(l, m)  = raw_score(l, m) / max(raw_score over all locations and months)
```

Key choices:

- **0.6 nectar / 0.4 pollen** — nectar is the larger carbohydrate reward; pollen is still
  required for brood.
- **`1 / sqrt(duration)`** — stops a year-round source (coconut) from adding full value to every
  month, while still letting it contribute. Short, intense blooms (coffee) keep proportionally
  more weight.
- **Global maximum normalisation** — keeps the four locations comparable, which is what a
  migration decision needs.
- **Zone match as the presence filter** — a plant only counts at locations whose agro-climatic
  zone is listed for it.

---

## Interpreting the results

- **March is the annual peak** at every location (mean 0.873), driven by the coffee, arecanut and
  mango bloom. April follows (0.701).
- **October–December is the dearth window** (0.087 at every location). Only coconut is
  documented as flowering, so this is the period a colony would need feeding or relocation.
- **LOC_01 and LOC_02 produce identical scores** because both sit in Zone 9 and the model works
  at zone resolution, not site resolution. This is a data-resolution limitation, not a bug.
- **LOC_04 (Mysuru) has a flatter, later profile** — its peak is April rather than March and it
  has no coffee signal at all.

---

## Assumptions and limitations

1. **Zone-level, not site-level.** A plant listed for a zone is assumed present somewhere in that
   zone. No field survey of the exact coordinates was carried out.
2. **Flowering months are indicative.** Published studies come mostly from Kodagu and northern
   Karnataka. Flowering shifts with rainfall, irrigation, altitude and variety.
3. **Ordinal ratings were converted to numbers.** Documented field ratings such as `P2N1` were
   mapped to 0–1 values by a fixed rule (see the methodology doc). That mapping is an analyst
   judgement.
4. **Two derived records.** Sunflower (Aug–Sep) and coriander (Jan–Feb) flowering windows are
   derived from sowing calendars and crop duration, and are labelled `estimated`.
5. **Not a honey-yield model.** Colony strength, weather, water, pesticides and management are
   outside scope.
6. **Out of scope by design.** This module does not implement location suitability scoring,
   migration optimisation, geographical mapping or the final integrated application.

---

## Regenerating the calendar

After editing `data/bee_flora.csv`, rebuild the calendar:

```python
import forage

calendar = forage.generate_flowering_calendar()      # computes and validates
forage.write_flowering_calendar(calendar)            # writes data/flowering_calendar.csv
print(calendar.head())
```

If the flora data is invalid (bad month number, missing value, duplicate ID, score outside 0–1),
generation raises `ValueError` with a specific message rather than writing a broken calendar.

---

## Research sources

Species-level citations and links are listed in
[`docs/BEE_FLORA_RESEARCH.md`](docs/BEE_FLORA_RESEARCH.md). Primary sources include:

- Nalini & Basavarajappa (2024), *Acta Entomologica and Zoologica* — three-year floral calendar
  for Kodagu district.
- Neelagund et al. (2025), *International Journal of Plant & Soil Science* — bee forage trees in
  Kodagu sacred groves and coffee agroecosystems.
- Hosamani (2024), *Journal of Scientific Research and Reports* — honeybee flora and blooming
  periods in northern Karnataka.
- ICAR-Indian Institute of Spices Research — cardamom cultivation and pollination.
- ICAR-CPCRI — arecanut and coconut.
- Boreux et al. (2013), *PNAS* — coffee flowering and pollination in Kodagu.
