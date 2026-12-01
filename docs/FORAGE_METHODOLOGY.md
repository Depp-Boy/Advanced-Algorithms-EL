# Forage Scoring Methodology

This document explains how `data/flowering_calendar.csv` is produced from
`data/bee_flora.csv` and `data/locations.csv`. It is written so that a reviewer can recompute any
number by hand.

The method is deliberately simple. There are five inputs per plant, one aggregation rule, and one
normalisation step. No machine learning, no weighting optimisation and no hidden calibration.

---

## 1. What is being measured

The forage score answers: *how much bee forage is available at location l in month m, relative to
the best location-month in this study?*

Forage = **nectar** (carbohydrate for flight and thermoregulation) + **pollen** (protein for brood
rearing). Both matter, and a dual-purpose plant is worth more than a nectar-only plant.

The score is **not** a honey-yield prediction. Honey production also depends on colony strength,
weather, water, pesticide exposure and management.

---

## 2. Inputs

### 2.1 Plant data (`data/bee_flora.csv`)

| Field | Role in the model |
|---|---|
| `flowering_months` | Which months the plant contributes |
| `nectar_availability` | Nectar value, 0–1 |
| `pollen_availability` | Pollen value, 0–1 |
| `relative_importance` | Overall forage value of the species, 0–1 |
| `geo_relevance` | How prominent the species is in the candidate districts, 0–1 |
| `agro_climatic_zones` | Which locations the plant is assumed to occur at |
| `data_confidence` | `documented` or `estimated` |

### 2.2 Location data (`data/locations.csv`)

Each location carries an agro-climatic zone. The four candidate locations map to zones 9, 9, 7
and 6.

### 2.3 From field ratings to numbers

Published bee-flora surveys rate plants ordinally. The Kodagu studies use `N1`/`N2`/`N3` for
nectar and `P1`/`P2`/`P3` for pollen, where higher numbers mean a stronger source. Those ratings
are converted with a fixed rule:

| Documented rating | Numeric value | Meaning |
|---|---|---|
| `N3` / `P3` | 1.00 | Very high |
| `N2` / `P2` | 0.75 | High |
| `N1` / `P1` | 0.50 | Moderate |
| not recorded | 0.00 | No documented reward |

This conversion is an **analyst judgement**, applied identically to every record. It preserves the
documented ordering but assumes the steps between ratings are roughly equal. The original rating
is quoted in each record's `notes` field so the conversion can be checked.

`relative_importance` and `geo_relevance` were assigned by the author from the same survey
evidence: species recorded with high relative abundance and high forage ratings score near 1.0,
occasional or low-value species score lower. These two fields are estimates even when the
flowering months are documented.

---

## 3. Per-plant value

For a plant *p* flowering in *k* months:

```
reward(p)  = 0.6 × nectar(p) + 0.4 × pollen(p)

plant_value(p) = geo_relevance(p)
               × relative_importance(p)
               × reward(p)
               × 1 / sqrt(k)
```

### Why 0.6 and 0.4?

Nectar is the larger and more limiting forage reward for a colony; pollen is required but is
collected in smaller quantities and is available from more sources. The split keeps pollen
material without letting a pollen-only plant outrank a strong dual-purpose plant. The weights are
transparent constants (`NECTAR_WEIGHT`, `POLLEN_WEIGHT` in `forage.py`) and easy to change.

### Why `1 / sqrt(k)`?

Without a length penalty, a plant flowering in twelve months would add its full value to every
month and flatten the calendar into a straight line. Dividing by `sqrt(k)` discounts long bloomers
while still rewarding them for being reliable:

| Flowering months | Penalty | Effect |
|---|---|---|
| 1 | 1.00 | Full value in its single month |
| 2 | 0.71 | Strong, concentrated pulse |
| 4 | 0.50 | Moderate spread |
| 12 | 0.29 | Small but continuous background supply |

The square root (rather than `1/k`) matters: a linear penalty would reduce coconut, the only
year-round source here, to almost nothing and would overstate the December dearth. With `1/sqrt`,
coconut still supplies a floor of about 0.09 in the lean months.

---

## 4. Aggregating to a location-month

A plant counts at a location only if the location's `agro_climatic_zone` appears in the plant's
zone list. This is the **geographical presence filter** — it is what keeps coffee out of the
Mysuru dry-zone score and keeps rain-fed field crops out of the coffee belt.

```
raw_score(l, m) = Σ plant_value(p)
                  for every plant p where
                      zone(l) ∈ zones(p)  AND  m ∈ flowering_months(p)
```

Months in which no listed plant flowers receive `0.0`. All twelve months are always present for
every location, so the output shape is fixed at 4 × 12 = 48 rows.

---

## 5. Normalisation

```
forage_score(l, m) = raw_score(l, m) / max(raw_score over all locations and months)
```

The global maximum (2.3901, at LOC_01 and LOC_02 in March) becomes 1.0000. Scores are clipped to
[0, 1] and rounded to 4 decimals. A `minmax` option exists in `normalize_forage_scores()` for
rescaling between the observed minimum and maximum.

**Why global rather than per-location?** Per-location normalisation would give every location a
1.0 peak, making a weak site look as good as a strong one. The migration optimizer compares
locations, so a shared scale is required.

---

## 6. Worked example — LOC_01 (Kodagu), March

March is the peak month at the Kodagu site. Ten species are documented as flowering then.

| Plant | Zone 9 | Flowers in March | `geo` | `imp` | nectar | pollen | Months | `plant_value` |
|---|---|---|---|---|---|---|---|---|
| Arecanut | yes | yes | 1.00 | 0.80 | 1.00 | 1.00 | 2 | 0.5657 |
| Robusta coffee | yes | yes | 1.00 | 0.90 | 0.75 | 0.75 | 2 | 0.4773 |
| Mango | yes | yes | 0.90 | 0.80 | 0.50 | 0.75 | 4 | 0.2160 |
| Coconut | yes | yes | 1.00 | 0.85 | 0.75 | 1.00 | 12 | 0.2086 |
| Jamun | yes | yes | 0.80 | 0.75 | 0.50 | 0.75 | 3 | 0.2078 |
| Arabica coffee | yes | yes | 1.00 | 0.70 | 0.50 | 0.50 | 3 | 0.2021 |
| Honge (Pongamia) | yes | yes | 0.70 | 0.80 | 0.50 | 0.75 | 3 | 0.1940 |
| Cashew | yes | yes | 0.60 | 0.60 | 0.75 | 0.75 | 3 | 0.1559 |
| Pongare (Erythrina) | yes | yes | 0.60 | 0.55 | 0.75 | 0.00 | 2 | 0.1050 |
| Wild cinnamon | yes | yes | 0.50 | 0.40 | 0.50 | 0.50 | 3 | 0.0577 |

Arecanut in full:

```
reward       = 0.6 × 1.00 + 0.4 × 1.00 = 1.00
plant_value  = 1.00 × 0.80 × 1.00 × 1/sqrt(2) = 0.565685
```

Summing the column gives `raw_score(LOC_01, Mar) = 2.3901`, the global maximum:

```
forage_score(LOC_01, Mar) = 2.3901 / 2.3901 = 1.0000
```

The same month at LOC_04 (Mysuru, Zone 6) excludes coffee, cashew and cinnamon, and swaps in
tamarind, sunflower and coriander in their own months. Its March sum is 1.392, giving
`0.5824` — a visibly weaker March, which is the intended result.

---

## 7. Validation rules

`validate_flowering_calendar()` returns a list of human-readable problems. It checks:

| Rule | Reason |
|---|---|
| Required columns present | Downstream code expects the shared schema |
| No missing `location_id`, `month`, `forage_score` | A gap would silently change a monthly mean |
| `month` is an integer in 1–12 | Stops month `0`, `13` or `"Mar"` reaching the optimizer |
| `forage_score` numeric and within [0, 1] | Keeps the scale comparable across modules |
| No duplicate `(location_id, month)` pairs | One score per location-month |
| Location IDs exist in `locations.csv` | Catches typos such as `LOC_9` |
| No location missing from the calendar | Catches a dropped site |
| Exactly 12 records per location, months 1–12 | The optimizer reads a full year |

`generate_flowering_calendar()` runs these checks and refuses to write a calendar that fails.

---

## 8. How to read the output

| Score band | Interpretation |
|---|---|
| 0.75 – 1.00 | Peak forage; the best window to place or keep colonies |
| 0.50 – 0.75 | Good forage; colony can build and store surplus |
| 0.25 – 0.50 | Moderate; some forage, colony growth slows |
| 0.00 – 0.25 | Dearth; feeding or relocation should be planned |

The generated calendar puts March at 0.873 (mean across locations) and October–December at 0.087.
The practical reading is: **the strong season is February–May, and the dearth runs from June,
bottoming out in October–December.**

---

## 9. Limitations of the method

1. **Zone resolution.** Two locations in the same zone (LOC_01, LOC_02) receive identical scores.
   Site-level flora surveys would separate them.
2. **Additive, not saturating.** Ten species flowering in one month add up linearly. In reality
   a colony's intake saturates once forage is abundant, so the model may overstate very rich
   months relative to merely good ones.
3. **No spatial competition.** Two apiaries in the same zone are assumed not to compete for the
   same forage.
4. **No weather.** Drought, unseasonal rain and heat can cancel a bloom; the model assumes a
   normal year.
5. **Ordinal conversion.** `P2` becoming `0.75` is an assumption, not a measurement.
6. **Two derived flowering windows.** Sunflower and coriander are labelled `estimated`.

These limitations are why the scores should guide planning and field checks, not replace them.

---

## 10. Reproducing the numbers

```python
import forage

# 1. Load and inspect the inputs
flora = forage.load_bee_flora()
sites = forage.load_locations()

# 2. Per-plant values, one row per plant-month
contributions = forage.calculate_plant_contributions(flora)

# 3. Unnormalised location-month sums
raw = forage.calculate_monthly_forage(flora, sites)

# 4. Scale to 0-1
calendar = forage.normalize_forage_scores(raw, method="max")

# 5. Full regeneration, with validation
calendar = forage.generate_flowering_calendar()
forage.write_flowering_calendar(calendar)
```
