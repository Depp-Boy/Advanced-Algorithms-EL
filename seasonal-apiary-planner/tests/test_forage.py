"""Tests for the Seasonal Forage Calendar module.

Run with:  python -m pytest tests/ -v
"""

from __future__ import annotations

import math

import pandas as pd
import pytest

import forage
import forage_view


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def flora() -> pd.DataFrame:
    return forage.load_bee_flora()


@pytest.fixture(scope="module")
def locations() -> pd.DataFrame:
    return forage.load_locations()


@pytest.fixture(scope="module")
def calendar() -> pd.DataFrame:
    return forage.load_flowering_calendar()


def make_flora(**overrides) -> pd.DataFrame:
    """Build a one-plant bee-flora frame that passes validation."""

    record = {
        "plant_id": "TEST_01",
        "common_name": "Test plant",
        "scientific_name": "Testus plantus",
        "family": "Testaceae",
        "plant_category": "Tree",
        "flowering_months": "1,2",
        "nectar_availability": 0.5,
        "pollen_availability": 0.5,
        "relative_importance": 1.0,
        "geo_relevance": 1.0,
        "agro_climatic_zones": "9",
        "data_confidence": "documented",
        "notes": "Synthetic record for tests.",
        "source": "Test source",
        "source_url": "https://example.org",
    }
    record.update(overrides)
    return pd.DataFrame([record])


def make_locations(zone: str = "9") -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "location_id": "LOC_04",
                "name": "Test site",
                "latitude": 12.3,
                "longitude": 76.6,
                "district": "Mysuru",
                "agro_climatic_zone": zone,
                "notes": "Synthetic location for tests.",
            }
        ]
    )


# ---------------------------------------------------------------------------
# 1. CSV loading
# ---------------------------------------------------------------------------


def test_load_bee_flora_returns_researched_dataset(flora):
    assert list(flora.columns) == list(forage.FLORA_REQUIRED_COLUMNS)
    assert 8 <= len(flora) <= 15
    assert flora["plant_id"].is_unique
    assert set(flora["data_confidence"]) <= {"documented", "estimated"}


def test_load_bee_flora_rejects_missing_column(tmp_path):
    broken = make_flora().drop(columns=["source_url"])
    path = tmp_path / "broken_flora.csv"
    broken.to_csv(path, index=False)

    with pytest.raises(ValueError, match="missing required columns"):
        forage.load_bee_flora(path)


def test_load_bee_flora_rejects_missing_values(tmp_path):
    broken = make_flora()
    broken.loc[0, "source"] = None
    path = tmp_path / "broken_flora.csv"
    broken.to_csv(path, index=False)

    with pytest.raises(ValueError, match="Missing values"):
        forage.load_bee_flora(path)


def test_load_locations_preserves_shared_location_ids(locations):
    assert list(locations["location_id"]) == ["LOC_01", "LOC_02", "LOC_03", "LOC_04"]
    assert list(locations["name"]) == [
        "Sample Site A (Kodagu Region)",
        "Sample Site B (Chikkamagaluru Region)",
        "Sample Site C (Shivamogga Region)",
        "Sample Site D (Mysuru Region)",
    ]


def test_load_locations_preserves_coordinates(locations):
    expected = {
        "LOC_01": (12.42, 75.74),
        "LOC_02": (13.32, 75.77),
        "LOC_03": (13.93, 75.57),
        "LOC_04": (12.30, 76.64),
    }
    for row in locations.itertuples():
        latitude, longitude = expected[row.location_id]
        assert row.latitude == pytest.approx(latitude)
        assert row.longitude == pytest.approx(longitude)


def test_load_flowering_calendar_has_shared_schema(calendar):
    assert list(calendar.columns) == list(forage.CALENDAR_COLUMNS)
    assert calendar["forage_score"].between(0, 1).all()


# ---------------------------------------------------------------------------
# 2. Month parsing and range validation
# ---------------------------------------------------------------------------


def test_parse_month_list_sorts_and_removes_duplicates():
    assert forage.parse_month_list("4,2,2") == [2, 4]
    assert forage.parse_month_list(" 12 ; 1 ") == [1, 12]
    assert forage.parse_month_list(7) == [7]


@pytest.mark.parametrize("value", ["0", "13", "-1", "abc", "", "1.5", True])
def test_parse_month_list_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        forage.parse_month_list(value)


def test_load_bee_flora_rejects_out_of_range_month(tmp_path):
    broken = make_flora(flowering_months="2,13")
    path = tmp_path / "bad_month.csv"
    broken.to_csv(path, index=False)

    with pytest.raises(ValueError, match="between 1 and 12"):
        forage.load_bee_flora(path)


# ---------------------------------------------------------------------------
# 3. Monthly scoring
# ---------------------------------------------------------------------------


def test_calculate_plant_contributions_uses_flowering_months_only():
    contributions = forage.calculate_plant_contributions(make_flora(flowering_months="3,5"))

    assert sorted(contributions["month"]) == [3, 5]
    assert contributions["contribution"].nunique() == 1


def test_calculate_plant_contributions_applies_duration_penalty():
    short = forage.calculate_plant_contributions(make_flora(flowering_months="1,2"))
    long = forage.calculate_plant_contributions(make_flora(flowering_months="1,2,3,4,5,6"))

    assert short["contribution"].iloc[0] > long["contribution"].iloc[0]
    expected_ratio = math.sqrt(6) / math.sqrt(2)
    assert short["contribution"].iloc[0] / long["contribution"].iloc[0] == pytest.approx(
        expected_ratio
    )


def test_calculate_plant_contributions_combines_nectar_and_pollen():
    contributions = forage.calculate_plant_contributions(
        make_flora(
            flowering_months="6",
            nectar_availability=1.0,
            pollen_availability=0.0,
            relative_importance=1.0,
            geo_relevance=1.0,
        )
    )

    assert contributions["contribution"].iloc[0] == pytest.approx(forage.NECTAR_WEIGHT)


def test_calculate_monthly_forage_covers_all_locations_and_months():
    monthly = forage.calculate_monthly_forage()

    assert len(monthly) == 4 * 12
    assert set(monthly["location_id"]) == {"LOC_01", "LOC_02", "LOC_03", "LOC_04"}
    assert sorted(monthly["month"].unique()) == list(range(1, 13))
    assert (monthly["raw_forage_score"] >= 0).all()

    duplicated = monthly.duplicated(subset=["location_id", "month"])
    assert not duplicated.any()


def test_calculate_monthly_forage_ignores_plants_outside_the_zone():
    monthly = forage.calculate_monthly_forage(
        bee_flora=make_flora(agro_climatic_zones="9"),
        locations=make_locations(zone="6"),
    )

    assert len(monthly) == 12
    assert monthly["raw_forage_score"].eq(0).all()


def test_calculate_monthly_forage_counts_plants_inside_the_zone():
    monthly = forage.calculate_monthly_forage(
        bee_flora=make_flora(agro_climatic_zones="6|9", flowering_months="3"),
        locations=make_locations(zone="6"),
    )

    march = monthly.loc[monthly["month"] == 3, "raw_forage_score"].iloc[0]
    assert march > 0
    assert monthly.loc[monthly["month"] != 3, "raw_forage_score"].eq(0).all()


# ---------------------------------------------------------------------------
# 4. Normalisation
# ---------------------------------------------------------------------------


def test_normalize_forage_scores_max_scales_peak_to_one():
    raw = pd.DataFrame(
        {
            "location_id": ["LOC_01", "LOC_01", "LOC_02"],
            "month": [1, 2, 1],
            "raw_forage_score": [2.0, 1.0, 0.5],
        }
    )
    normalized = forage.normalize_forage_scores(raw, method="max")

    assert normalized["forage_score"].max() == pytest.approx(1.0)
    assert list(normalized["forage_score"]) == [1.0, 0.5, 0.25]


def test_normalize_forage_scores_minmax_scales_between_zero_and_one():
    raw = pd.DataFrame(
        {
            "location_id": ["LOC_01", "LOC_01", "LOC_02"],
            "month": [1, 2, 1],
            "raw_forage_score": [4.0, 2.0, 6.0],
        }
    )
    normalized = forage.normalize_forage_scores(raw, method="minmax")

    assert normalized["forage_score"].min() == pytest.approx(0.0)
    assert normalized["forage_score"].max() == pytest.approx(1.0)


def test_normalize_forage_scores_rejects_all_zero_input():
    raw = pd.DataFrame(
        {"location_id": ["LOC_01"], "month": [1], "raw_forage_score": [0.0]}
    )

    with pytest.raises(ValueError, match="all raw forage scores are zero"):
        forage.normalize_forage_scores(raw)


def test_normalize_forage_scores_rejects_unknown_method():
    raw = pd.DataFrame(
        {"location_id": ["LOC_01"], "month": [1], "raw_forage_score": [1.0]}
    )

    with pytest.raises(ValueError, match="method must be"):
        forage.normalize_forage_scores(raw, method="zscore")


# ---------------------------------------------------------------------------
# 5. Generated calendar: schema and ranges
# ---------------------------------------------------------------------------


def test_generate_flowering_calendar_matches_shared_schema():
    generated = forage.generate_flowering_calendar()

    assert list(generated.columns) == ["location_id", "month", "forage_score"]
    assert len(generated) == 4 * 12
    assert generated["forage_score"].between(0, 1).all()
    assert generated["forage_score"].max() == pytest.approx(1.0)


def test_shipped_calendar_matches_generated_calendar(calendar):
    generated = forage.generate_flowering_calendar()
    merged = calendar.merge(
        generated, on=["location_id", "month"], suffixes=("_shipped", "_generated")
    )

    assert len(merged) == len(generated)
    assert (
        merged["forage_score_shipped"].round(4) == merged["forage_score_generated"].round(4)
    ).all()


def test_every_location_has_twelve_records(calendar):
    counts = calendar.groupby("location_id").size()

    assert (counts == 12).all()
    assert sorted(counts.index) == ["LOC_01", "LOC_02", "LOC_03", "LOC_04"]


# ---------------------------------------------------------------------------
# 6. Validation: duplicates, missing months, ranges, location consistency
# ---------------------------------------------------------------------------


def test_validate_accepts_shipped_calendar(calendar, locations):
    assert forage.validate_flowering_calendar(calendar, locations=locations) == []


def test_validate_detects_duplicate_records(calendar, locations):
    duplicated = pd.concat([calendar, calendar.iloc[[0]]], ignore_index=True)
    issues = forage.validate_flowering_calendar(duplicated, locations=locations)

    assert any("Duplicate record" in issue for issue in issues)


def test_validate_detects_missing_month(calendar, locations):
    incomplete = calendar[~((calendar["location_id"] == "LOC_01") & (calendar["month"] == 6))]
    issues = forage.validate_flowering_calendar(incomplete, locations=locations)

    assert any("expected 12" in issue for issue in issues)


def test_validate_detects_out_of_range_score(calendar, locations):
    broken = calendar.copy()
    broken.loc[0, "forage_score"] = 1.5
    issues = forage.validate_flowering_calendar(broken, locations=locations)

    assert any("between 0 and 1" in issue for issue in issues)


def test_validate_detects_negative_score(calendar, locations):
    broken = calendar.copy()
    broken.loc[0, "forage_score"] = -0.1
    issues = forage.validate_flowering_calendar(broken, locations=locations)

    assert any("between 0 and 1" in issue for issue in issues)


def test_validate_detects_unknown_location_id(calendar, locations):
    broken = calendar.copy()
    broken.loc[0, "location_id"] = "LOC_99"
    issues = forage.validate_flowering_calendar(broken, locations=locations)

    assert any("unknown location_id" in issue for issue in issues)


def test_validate_detects_invalid_month_number(calendar, locations):
    broken = calendar.copy()
    broken.loc[0, "month"] = 13
    issues = forage.validate_flowering_calendar(broken, locations=locations)

    assert any("Invalid month" in issue for issue in issues)


def test_validate_detects_missing_values(calendar, locations):
    broken = calendar.copy()
    broken.loc[0, "forage_score"] = None
    issues = forage.validate_flowering_calendar(broken, locations=locations)

    assert any("missing forage_score" in issue for issue in issues)


def test_validate_raises_when_requested(calendar, locations):
    broken = calendar.copy()
    broken.loc[0, "forage_score"] = 2.0

    with pytest.raises(ValueError):
        forage.validate_flowering_calendar(broken, locations=locations, raise_on_error=True)


def test_validate_detects_missing_columns():
    issues = forage.validate_flowering_calendar(pd.DataFrame({"location_id": ["LOC_01"]}))

    assert any("Missing required columns" in issue for issue in issues)


# ---------------------------------------------------------------------------
# 7. Heatmap data preparation and summary helpers
# ---------------------------------------------------------------------------


def test_heatmap_uses_locations_as_rows_and_months_as_columns(calendar, locations):
    figure = forage_view.create_forage_heatmap(calendar, locations)

    assert len(figure.data) == 1
    heatmap = figure.data[0]
    assert heatmap.type == "heatmap"
    assert list(heatmap.x) == list(forage.MONTH_NAMES)
    assert len(heatmap.y) == 4
    assert heatmap.z.shape == (4, 12)
    assert heatmap.zmin == 0 and heatmap.zmax == 1


def test_heatmap_labels_include_location_ids(calendar, locations):
    figure = forage_view.create_forage_heatmap(calendar, locations)
    labels = list(figure.data[0].y)

    assert labels[0].startswith("LOC_01")
    assert "Kodagu" in labels[0]
    assert len(labels) == len(set(labels))


def test_heatmap_hover_reports_location_month_and_score(calendar, locations):
    template = forage_view.create_forage_heatmap(calendar, locations).data[0].hovertemplate

    assert "%{y}" in template
    assert "%{x}" in template
    assert "%{z" in template


def test_heatmap_titles_are_present(calendar, locations):
    figure = forage_view.create_forage_heatmap(calendar, locations)

    assert figure.layout.title.text
    assert figure.layout.xaxis.title.text == "Month"
    assert figure.layout.yaxis.title.text == "Candidate apiary location"


def test_monthly_summary_has_one_row_per_month(calendar):
    summary = forage_view.get_monthly_forage_summary(calendar)

    assert len(summary) == 12
    assert list(summary["month"]) == list(range(1, 13))
    assert list(summary["month_name"]) == list(forage.MONTH_NAMES)
    assert summary["average_score"].between(0, 1).all()
    assert (summary["lowest_score"] <= summary["average_score"]).all()
    assert (summary["average_score"] <= summary["highest_score"]).all()


def test_monthly_summary_assigns_availability_levels(calendar):
    summary = forage_view.get_monthly_forage_summary(calendar)

    assert set(summary["availability_level"]) <= {"High", "Moderate", "Low", "Very low"}
    for row in summary.itertuples():
        if row.average_score >= 0.75:
            assert row.availability_level == "High"
        elif row.average_score >= 0.50:
            assert row.availability_level == "Moderate"
        elif row.average_score >= 0.25:
            assert row.availability_level == "Low"
        else:
            assert row.availability_level == "Very low"


def test_location_extremes_match_the_calendar(calendar):
    extremes = forage_view.get_location_extremes(calendar, "LOC_01")
    rows = calendar.loc[calendar["location_id"] == "LOC_01"]

    assert extremes["highest_score"] == pytest.approx(rows["forage_score"].max())
    assert extremes["lowest_score"] == pytest.approx(rows["forage_score"].min())
    assert extremes["highest_month_name"] == forage.month_name(extremes["highest_month"])


def test_location_extremes_rejects_unknown_location(calendar):
    with pytest.raises(ValueError, match="No calendar records"):
        forage_view.get_location_extremes(calendar, "LOC_99")


def test_trend_chart_returns_twelve_monthly_points(calendar, locations):
    figure = forage_view.create_forage_trend_chart(calendar, "LOC_04", locations)

    assert len(figure.data) == 1
    assert list(figure.data[0].x) == list(forage.MONTH_NAMES)
    assert len(figure.data[0].y) == 12
