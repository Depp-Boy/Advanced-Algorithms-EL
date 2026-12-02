"""Seasonal forage calendar: data loading, scoring and validation.

This module turns a documented list of bee-forage plants into a month-by-month
forage score for each candidate apiary location. It is deliberately small and
explainable: every number in the output can be traced back to a plant record
and a documented flowering period.

The module is independent of the rest of the project. It only needs the shared
location identifiers (``LOC_01`` ... ``LOC_04``) and the shared calendar schema
``location_id, month, forage_score``.
"""

from __future__ import annotations

import math
import numbers
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Paths and constants
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
BEE_FLORA_PATH = DATA_DIR / "bee_flora.csv"
LOCATIONS_PATH = DATA_DIR / "locations.csv"
CALENDAR_PATH = DATA_DIR / "flowering_calendar.csv"

MONTH_NUMBERS = tuple(range(1, 13))
MONTH_NAMES = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)
MONTH_NAME_LOOKUP = {name.lower(): number for number, name in zip(MONTH_NUMBERS, MONTH_NAMES)}
MONTH_NAME_LOOKUP.update(
    {
        "january": 1,
        "february": 2,
        "march": 3,
        "april": 4,
        "may": 5,
        "june": 6,
        "july": 7,
        "august": 8,
        "september": 9,
        "october": 10,
        "november": 11,
        "december": 12,
    }
)

# A hive needs nectar (energy) and pollen (protein). Nectar is weighted higher
# because it is the larger and more limiting forage reward, but pollen is not
# ignored: a nectar-only source is worth less than a dual-purpose plant.
NECTAR_WEIGHT = 0.6
POLLEN_WEIGHT = 0.4

SCORE_DECIMALS = 4

CALENDAR_COLUMNS = ("location_id", "month", "forage_score")
RAW_FORAGE_COLUMN = "raw_forage_score"

FLORA_REQUIRED_COLUMNS = (
    "plant_id",
    "common_name",
    "scientific_name",
    "family",
    "plant_category",
    "flowering_months",
    "nectar_availability",
    "pollen_availability",
    "relative_importance",
    "geo_relevance",
    "agro_climatic_zones",
    "data_confidence",
    "notes",
    "source",
    "source_url",
)

LOCATION_REQUIRED_COLUMNS = (
    "location_id",
    "name",
    "latitude",
    "longitude",
    "district",
    "agro_climatic_zone",
    "notes",
)

VALID_CONFIDENCE_VALUES = ("documented", "estimated")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _require_columns(frame: pd.DataFrame, required, label: str) -> None:
    """Raise a clear error when a required column is missing."""

    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError(f"{label} is missing required columns: {missing}")


def _require_not_empty(frame: pd.DataFrame, label: str) -> None:
    if frame.empty:
        raise ValueError(f"{label} must contain at least one row.")


def _read_csv(path: Path, label: str) -> pd.DataFrame:
    """Read a CSV file, failing early when the file does not exist."""

    if not Path(path).is_file():
        raise FileNotFoundError(f"Could not find {label} at: {path}")
    frame = pd.read_csv(path)
    _require_not_empty(frame, label)
    return frame


def parse_month_list(value) -> list[int]:
    """Convert a flowering-month field into a sorted list of month numbers.

    Accepts strings such as ``"2,3,4"`` (the format used in ``bee_flora.csv``),
    a single month number, or an iterable of month numbers. Raises
    :class:`ValueError` for empty input, non-numeric values and months outside
    the range 1-12.
    """

    if isinstance(value, str):
        text = value.replace(";", ",").replace("|", ",")
        raw_items = [item.strip() for item in text.split(",") if item.strip()]
        if not raw_items:
            raise ValueError("Flowering months must not be empty.")
    elif isinstance(value, numbers.Integral) and not isinstance(value, bool):
        raw_items = [value]
    elif isinstance(value, (list, tuple, set, np.ndarray, pd.Series)):
        raw_items = list(value)
        if not raw_items:
            raise ValueError("Flowering months must not be empty.")
    else:
        raise ValueError(f"Unsupported flowering-months value: {value!r}")

    months = []
    for item in raw_items:
        if isinstance(item, bool):
            raise ValueError(f"Invalid month value: {item!r}")
        try:
            month = int(str(item).strip())
        except (TypeError, ValueError):
            raise ValueError(f"Month values must be whole numbers, got: {item!r}") from None
        if month not in MONTH_NUMBERS:
            raise ValueError(f"Month must be between 1 and 12, got: {month}")
        months.append(month)

    return sorted(set(months))


def parse_zone_list(value) -> list[str]:
    """Convert a pipe-separated agro-climatic-zone field into a list of strings."""

    if isinstance(value, str):
        zones = [zone.strip() for zone in value.split("|") if zone.strip()]
    elif isinstance(value, (list, tuple, set, np.ndarray, pd.Series)):
        zones = [str(zone).strip() for zone in value if str(zone).strip()]
    elif isinstance(value, numbers.Integral) and not isinstance(value, bool):
        zones = [str(value)]
    else:
        raise ValueError(f"Unsupported agro-climatic-zone value: {value!r}")

    if not zones:
        raise ValueError("Agro-climatic zones must not be empty.")
    return sorted(set(zones))


def month_name(month: int) -> str:
    """Return the short English name for a month number."""

    if month not in MONTH_NUMBERS:
        raise ValueError(f"Month must be between 1 and 12, got: {month}")
    return MONTH_NAMES[month - 1]


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def load_bee_flora(path: Path | str = BEE_FLORA_PATH) -> pd.DataFrame:
    """Load and validate the bee-forage plant list.

    Returns the plant table with the numeric score columns converted to floats
    and the flowering months / zone fields validated. ``data_confidence`` must
    be either ``documented`` or ``estimated`` so that researched and derived
    records stay distinguishable.
    """

    flora = _read_csv(path, "bee flora dataset")
    _require_columns(flora, FLORA_REQUIRED_COLUMNS, "Bee flora dataset")

    flora = flora.copy()
    flora["plant_id"] = flora["plant_id"].astype(str).str.strip()

    if flora["plant_id"].eq("").any():
        raise ValueError("Bee flora dataset contains an empty plant_id.")
    if flora["plant_id"].duplicated().any():
        duplicates = flora.loc[flora["plant_id"].duplicated(), "plant_id"].tolist()
        raise ValueError(f"Duplicate plant_id values found: {duplicates}")

    for column in FLORA_REQUIRED_COLUMNS:
        if flora[column].isna().any():
            raise ValueError(f"Missing values found in column: {column}")

    for column in ("nectar_availability", "pollen_availability", "relative_importance", "geo_relevance"):
        try:
            flora[column] = pd.to_numeric(flora[column], errors="raise")
        except (TypeError, ValueError):
            raise ValueError(f"Column {column} must be numeric.") from None

        if not np.isfinite(flora[column].to_numpy(dtype=float)).all():
            raise ValueError(f"Column {column} must contain finite numbers.")
        if ((flora[column] < 0) | (flora[column] > 1)).any():
            raise ValueError(f"Column {column} must be between 0 and 1.")

    if (flora["relative_importance"] <= 0).any():
        raise ValueError("relative_importance must be greater than 0.")

    unknown_confidence = sorted(set(flora["data_confidence"]) - set(VALID_CONFIDENCE_VALUES))
    if unknown_confidence:
        raise ValueError(
            "data_confidence must be one of "
            f"{VALID_CONFIDENCE_VALUES}, found: {unknown_confidence}"
        )

    for value in flora["flowering_months"]:
        parse_month_list(value)
    for value in flora["agro_climatic_zones"]:
        parse_zone_list(value)

    return flora.reset_index(drop=True)


def load_locations(path: Path | str = LOCATIONS_PATH) -> pd.DataFrame:
    """Load and validate the candidate apiary locations."""

    locations = _read_csv(path, "locations dataset")
    _require_columns(locations, LOCATION_REQUIRED_COLUMNS, "Locations dataset")

    locations = locations.copy()
    locations["location_id"] = locations["location_id"].astype(str).str.strip()

    if locations["location_id"].eq("").any():
        raise ValueError("Locations dataset contains an empty location_id.")
    if locations["location_id"].duplicated().any():
        duplicates = locations.loc[locations["location_id"].duplicated(), "location_id"].tolist()
        raise ValueError(f"Duplicate location_id values found: {duplicates}")

    for column in LOCATION_REQUIRED_COLUMNS:
        if locations[column].isna().any():
            raise ValueError(f"Missing values found in column: {column}")

    for column, minimum, maximum in (("latitude", -90, 90), ("longitude", -180, 180)):
        try:
            locations[column] = pd.to_numeric(locations[column], errors="raise")
        except (TypeError, ValueError):
            raise ValueError(f"Column {column} must be numeric.") from None
        if ((locations[column] < minimum) | (locations[column] > maximum)).any():
            raise ValueError(f"Column {column} must be between {minimum} and {maximum}.")

    locations["agro_climatic_zone"] = locations["agro_climatic_zone"].astype(str).str.strip()
    return locations.reset_index(drop=True)


def load_flowering_calendar(path: Path | str = CALENDAR_PATH) -> pd.DataFrame:
    """Load the forage calendar and return it with numeric month/score columns."""

    calendar = _read_csv(path, "flowering calendar")
    _require_columns(calendar, CALENDAR_COLUMNS, "Flowering calendar")

    calendar = calendar[list(CALENDAR_COLUMNS)].copy()
    calendar["location_id"] = calendar["location_id"].astype(str).str.strip()

    try:
        calendar["month"] = pd.to_numeric(calendar["month"], errors="raise").astype(int)
        calendar["forage_score"] = pd.to_numeric(calendar["forage_score"], errors="raise")
    except (TypeError, ValueError):
        raise ValueError("Month and forage_score columns must be numeric.") from None

    return calendar.sort_values(["location_id", "month"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def calculate_plant_contributions(bee_flora: pd.DataFrame) -> pd.DataFrame:
    """Score every plant for every month in which it flowers.

    The contribution of a plant combines four documented or estimated inputs:

    ``geo_relevance``        how prominent the plant is in the local landscape
    ``relative_importance``  how valuable the plant is as a bee forage source
    ``nectar``/``pollen``    availability, combined 0.6/0.4
    ``1 / sqrt(duration)``   a length penalty, so that a plant flowering all
                             year cannot dominate a short, intense bloom

    Returns a frame with ``plant_id``, ``month`` and ``contribution``.
    """

    if not isinstance(bee_flora, pd.DataFrame):
        raise ValueError("bee_flora must be a pandas DataFrame.")

    _require_columns(bee_flora, FLORA_REQUIRED_COLUMNS, "Bee flora dataset")

    rows = []
    for record in bee_flora.itertuples(index=False):
        months = parse_month_list(record.flowering_months)
        reward = (
            NECTAR_WEIGHT * float(record.nectar_availability)
            + POLLEN_WEIGHT * float(record.pollen_availability)
        )
        base = (
            float(record.geo_relevance)
            * float(record.relative_importance)
            * reward
            / math.sqrt(len(months))
        )
        for month in months:
            rows.append({"plant_id": record.plant_id, "month": month, "contribution": base})

    return pd.DataFrame(rows, columns=["plant_id", "month", "contribution"])


def _explode_flora_zones(bee_flora: pd.DataFrame) -> pd.DataFrame:
    """Expand the pipe-separated zone field into one row per plant and zone."""

    rows = []
    for record in bee_flora.itertuples(index=False):
        for zone in parse_zone_list(record.agro_climatic_zones):
            rows.append({"plant_id": record.plant_id, "agro_climatic_zone": zone})
    return pd.DataFrame(rows, columns=["plant_id", "agro_climatic_zone"])


def calculate_monthly_forage(
    bee_flora: pd.DataFrame | None = None,
    locations: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Calculate the unnormalised forage score for every location and month.

    A plant contributes to a location only when the location's agro-climatic
    zone is listed for that plant (its geographical presence) *and* the plant
    flowers in that month. The result covers all 12 months of every location,
    with ``0.0`` where nothing is documented as flowering.

    Returns a frame with ``location_id``, ``month`` and ``raw_forage_score``.
    """

    flora = load_bee_flora() if bee_flora is None else bee_flora
    sites = load_locations() if locations is None else locations

    contributions = calculate_plant_contributions(flora)
    plant_zones = _explode_flora_zones(flora)

    pairs = contributions.merge(plant_zones, on="plant_id", how="inner")
    by_zone_month = (
        pairs.groupby(["agro_climatic_zone", "month"], as_index=False)["contribution"].sum()
    )

    grid = pd.MultiIndex.from_product(
        [sites["location_id"].tolist(), list(MONTH_NUMBERS)],
        names=["location_id", "month"],
    ).to_frame(index=False)
    grid["agro_climatic_zone"] = grid["location_id"].map(
        sites.set_index("location_id")["agro_climatic_zone"]
    )

    # Normalize zone identifiers before merging.
    # Flora zones are strings (e.g. "9"), while location zones may be integers (e.g. 9).
    grid["agro_climatic_zone"] = grid["agro_climatic_zone"].astype(str).str.strip()
    by_zone_month["agro_climatic_zone"] = (
        by_zone_month["agro_climatic_zone"].astype(str).str.strip()
    )

    merged = grid.merge(by_zone_month, on=["agro_climatic_zone", "month"], how="left")
    merged[RAW_FORAGE_COLUMN] = merged["contribution"].fillna(0.0).astype(float)

    return merged[["location_id", "month", RAW_FORAGE_COLUMN]].sort_values(
        ["location_id", "month"]
    ).reset_index(drop=True)


def normalize_forage_scores(monthly_forage: pd.DataFrame, method: str = "max") -> pd.DataFrame:
    """Scale raw forage scores into the shared 0-1 range.

    ``method="max"`` divides every score by the largest score across all
    locations and months. This keeps locations comparable with each other,
    which is what the calendar heatmap and the migration optimizer need.
    ``method="minmax"`` rescales between the observed minimum and maximum.

    Returns a frame with ``location_id``, ``month`` and ``forage_score``.
    """

    if not isinstance(monthly_forage, pd.DataFrame):
        raise ValueError("monthly_forage must be a pandas DataFrame.")
    _require_not_empty(monthly_forage, "Monthly forage data")

    column = RAW_FORAGE_COLUMN if RAW_FORAGE_COLUMN in monthly_forage.columns else "forage_score"
    _require_columns(monthly_forage, ("location_id", "month", column), "Monthly forage data")

    scores = pd.to_numeric(monthly_forage[column], errors="raise").astype(float)
    if not np.isfinite(scores.to_numpy()).all():
        raise ValueError("Forage scores must be finite numbers.")
    if (scores < 0).any():
        raise ValueError("Raw forage scores must not be negative.")

    if method == "max":
        maximum = scores.max()
        if maximum <= 0:
            raise ValueError("Cannot normalise: all raw forage scores are zero.")
        normalized = scores / maximum
    elif method == "minmax":
        minimum, maximum = scores.min(), scores.max()
        if maximum <= minimum:
            raise ValueError("Cannot normalise: all raw forage scores are identical.")
        normalized = (scores - minimum) / (maximum - minimum)
    else:
        raise ValueError("method must be either 'max' or 'minmax'.")

    result = monthly_forage[["location_id", "month"]].copy()
    result["month"] = result["month"].astype(int)
    result["forage_score"] = np.clip(normalized, 0.0, 1.0).round(SCORE_DECIMALS)

    return result.sort_values(["location_id", "month"]).reset_index(drop=True)


def generate_flowering_calendar(
    bee_flora: pd.DataFrame | None = None,
    locations: pd.DataFrame | None = None,
    method: str = "max",
) -> pd.DataFrame:
    """Build the complete forage calendar in the shared CSV schema."""

    monthly = calculate_monthly_forage(bee_flora=bee_flora, locations=locations)
    calendar = normalize_forage_scores(monthly, method=method)

    issues = validate_flowering_calendar(calendar, locations=locations)
    if issues:
        raise ValueError("Generated calendar failed validation: " + "; ".join(issues))

    return calendar[list(CALENDAR_COLUMNS)]


def write_flowering_calendar(calendar: pd.DataFrame, path: Path | str = CALENDAR_PATH) -> Path:
    """Write the calendar to disk using the shared three-column schema."""

    _require_columns(calendar, CALENDAR_COLUMNS, "Flowering calendar")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    calendar[list(CALENDAR_COLUMNS)].to_csv(target, index=False)
    return target


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def validate_flowering_calendar(
    calendar: pd.DataFrame,
    locations: pd.DataFrame | None = None,
    raise_on_error: bool = False,
) -> list[str]:
    """Check a forage calendar against the shared schema and value rules.

    Returns a list of human-readable problems (empty when the calendar is
    valid). Pass ``raise_on_error=True`` to raise :class:`ValueError` instead.
    """

    issues: list[str] = []

    if not isinstance(calendar, pd.DataFrame):
        raise ValueError("calendar must be a pandas DataFrame.")

    missing_columns = [column for column in CALENDAR_COLUMNS if column not in calendar.columns]
    if missing_columns:
        issues.append(f"Missing required columns: {missing_columns}")
        if raise_on_error:
            raise ValueError("; ".join(issues))
        return issues

    frame = calendar[list(CALENDAR_COLUMNS)].copy()

    if frame.empty:
        issues.append("Calendar contains no records.")
        if raise_on_error:
            raise ValueError("; ".join(issues))
        return issues

    if frame["location_id"].isna().any():
        issues.append("Calendar contains missing location_id values.")
    if frame["month"].isna().any():
        issues.append("Calendar contains missing month values.")
    if frame["forage_score"].isna().any():
        issues.append("Calendar contains missing forage_score values.")

    numeric_months = pd.to_numeric(frame["month"], errors="coerce")
    invalid_month_rows = frame.loc[numeric_months.isna() | ~numeric_months.isin(MONTH_NUMBERS)]
    for _, row in invalid_month_rows.iterrows():
        issues.append(f"Invalid month value: {row['month']!r} (must be 1-12).")

    numeric_scores = pd.to_numeric(frame["forage_score"], errors="coerce")
    invalid_score_rows = frame.loc[numeric_scores.isna()]
    for _, row in invalid_score_rows.iterrows():
        issues.append(
            f"Non-numeric forage_score for {row['location_id']} / month {row['month']}: "
            f"{row['forage_score']!r}"
        )

    finite_scores = numeric_scores.dropna()
    outside_range = frame.loc[finite_scores.index[(finite_scores < 0) | (finite_scores > 1)]]
    for _, row in outside_range.iterrows():
        issues.append(
            f"forage_score must be between 0 and 1, found {row['forage_score']} "
            f"for {row['location_id']} / month {row['month']}."
        )

    duplicated = frame.duplicated(subset=["location_id", "month"], keep=False)
    for (location_id, month), _ in frame.loc[duplicated].groupby(["location_id", "month"]):
        issues.append(f"Duplicate record for {location_id} / month {month}.")

    if locations is not None:
        _require_columns(locations, ("location_id",), "Locations dataset")
        known = set(locations["location_id"].astype(str))
        unknown = sorted(set(frame["location_id"].astype(str)) - known)
        if unknown:
            issues.append(f"Calendar contains unknown location_id values: {unknown}")

        expected = set(known)
        present = set(frame["location_id"].astype(str))
        absent = sorted(expected - present)
        if absent:
            issues.append(f"Calendar is missing locations: {absent}")

        for location_id in sorted(present):
            months = sorted(
                pd.to_numeric(
                    frame.loc[frame["location_id"].astype(str) == location_id, "month"],
                    errors="coerce",
                ).dropna().astype(int)
            )
            if len(months) != 12:
                issues.append(
                    f"{location_id} has {len(months)} monthly records, expected 12."
                )
            elif months != list(MONTH_NUMBERS):
                issues.append(f"{location_id} does not cover months 1-12 exactly once.")
    else:
        for location_id, group in frame.groupby(frame["location_id"].astype(str)):
            if len(group) != 12:
                issues.append(f"{location_id} has {len(group)} monthly records, expected 12.")

    if raise_on_error and issues:
        raise ValueError("; ".join(issues))

    return issues


def summarize_calendar(calendar: pd.DataFrame) -> pd.DataFrame:
    """Return the mean, best and worst month across all locations."""

    _require_columns(calendar, CALENDAR_COLUMNS, "Flowering calendar")
    summary = (
        calendar.groupby("month")["forage_score"]
        .agg(mean_score="mean", min_score="min", max_score="max")
        .reindex(MONTH_NUMBERS)
        .reset_index()
    )
    summary["month_name"] = [month_name(month) for month in summary["month"]]
    return summary[["month", "month_name", "mean_score", "min_score", "max_score"]]
