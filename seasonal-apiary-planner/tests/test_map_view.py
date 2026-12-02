"""Unit and integration tests for the map visualization module (map_view.py).

Run from seasonal-apiary-planner/:
    python -m unittest tests.test_map_view -v
    python tests/test_map_view.py
"""
import os
import shutil
import sys
import tempfile
import unittest
import warnings
from pathlib import Path

import pandas as pd

# Ensure the project root is importable when running tests from any working directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import map_view as mv  # noqa: E402

HERE = str(PROJECT_ROOT)


def _raises(fn, *a, **k):
    try:
        fn(*a, **k)
    except ValueError:
        return True
    raise AssertionError(f"{fn.__name__} should raise ValueError")


# ---------------- Day 1: core behaviour ----------------
def test_levels():
    assert mv.suitability_level(0.70) == "High"
    assert mv.suitability_level(0.69) == "Medium"
    assert mv.suitability_level(0.40) == "Medium"
    assert mv.suitability_level(0.39) == "Low"
    assert mv.suitability_level(float("nan")) == "N/A"
    assert mv.suitability_level(None) == "N/A"


def test_sample_map_builds():
    html = mv.build_map(mv.sample_locations(), schedule=mv.sample_schedule(),
                        forage=mv.sample_forage(), month=3, sample=True).get_root().render()
    assert "Sample Location 1" in html and "Optimized route" in html
    assert "SAMPLE / SIMULATED" in html


def test_minimal_schema_without_scores():
    df = pd.DataFrame({"location_id": ["A", "B"], "name": ["a", "b"],
                       "latitude": [15.0, 15.2], "longitude": [76.0, 76.3]})
    assert mv.LEVEL_COLORS["N/A"] in mv.build_map(df).get_root().render()


def test_single_location():
    df = pd.DataFrame({"location_id": ["A"], "name": ["a"],
                       "latitude": [15.0], "longitude": [76.0]})
    mv.build_map(df, schedule=["A", "A"])


def test_suitability_inputs():
    locs = mv.sample_locations().drop(columns="suitability_score")
    d = {lid: 0.9 for lid in locs["location_id"]}
    for s in (d, pd.Series(d), [0.9] * len(locs),
              pd.DataFrame({"location_id": list(d), "suitability_score": list(d.values())}),
              pd.DataFrame({"suitability_score": list(d.values())}, index=list(d))):
        out = mv._attach_suitability(locs, s)
        assert (out["suitability_score"] == 0.9).all(), type(s)


def test_schedule_list_and_unknown_id():
    locs = mv.sample_locations()
    mv.build_map(locs, schedule=["L1", "L2", "L2", "L3"])
    _raises(mv.build_map, locs, schedule=["L1", "L99"])


def test_route_summary():
    s = mv.route_summary(mv.sample_locations(), ["L1", "L1", "L2"])
    assert list(s["action"]) == ["Start", "Stay", "Move"]


def test_bad_columns():
    _raises(mv.validate_locations, pd.DataFrame({"foo": [1]}))
    _raises(mv.validate_locations, pd.DataFrame(
        {"location_id": ["A", "A"], "name": ["a", "b"],
         "latitude": [1, 2], "longitude": [1, 2]}))
    _raises(mv.validate_locations, pd.DataFrame(
        {"location_id": ["A"], "name": ["a"], "latitude": [200], "longitude": [1]}))


# ---------------- Day 2: integration tolerance + new features ----------------
def test_column_aliases():
    """Teammates may use lat/lon, ID, Suitability, Month names etc."""
    locs = pd.DataFrame({"Location_ID": ["L1", "L2"], "Location Name": ["a", "b"],
                         "Lat": [15.0, 15.2], "Lng": [76.0, 76.3],
                         "Suitability": [0.8, 0.3]})
    v = mv.validate_locations(locs)
    assert list(v.columns[:4]) == ["location_id", "name", "latitude", "longitude"]
    sched = pd.DataFrame({"Month": ["Jan", "Feb", "March"], "Location": ["L1", "L2", "L2"]})
    forage = pd.DataFrame({"location_id": ["L1", "L2"], "Month": ["January", "1"],
                           "forage_score": [0.5, 0.6]})
    html = mv.build_map(locs, schedule=sched, forage=forage, month="Jan").get_root().render()
    assert "Optimized route" in html


def test_name_optional():
    v = mv.validate_locations(pd.DataFrame({"location_id": ["L1"], "latitude": [15],
                                            "longitude": [76]}))
    assert v["name"].iloc[0] == "L1"


def test_schedule_row_order_kept():
    """Season starting in October must not be re-sorted to January."""
    sch = pd.DataFrame({"month": [10, 11, 12, 1], "location_id": ["L1", "L2", "L3", "L4"]})
    s = mv.route_summary(mv.sample_locations(), sch)
    assert list(s["location_id"]) == ["L1", "L2", "L3", "L4"]
    sch2 = sch.assign(step=[4, 3, 2, 1])
    assert list(mv.route_summary(mv.sample_locations(), sch2)["location_id"]) == \
        ["L4", "L3", "L2", "L1"]


def test_bad_month_in_schedule():
    _raises(mv.build_map, mv.sample_locations(),
            schedule=pd.DataFrame({"month": [1, 13], "location_id": ["L1", "L2"]}))


def test_compare_route_and_color_by_forage():
    html = mv.build_map(mv.sample_locations(), schedule=mv.sample_schedule(),
                        compare_schedule=mv.sample_baseline_schedule(),
                        forage=mv.sample_forage(), month=4,
                        color_by="forage").get_root().render()
    assert "Baseline route" in html and "Forage (Apr)" in html
    assert "Colonies in Apr" in html


def test_color_by_forage_without_data_falls_back():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        html = mv.build_map(mv.sample_locations(), color_by="forage").get_root().render()
    assert any("falling back" in str(x.message) for x in w)
    assert "<b>Suitability</b>" in html


def test_warns_on_unnormalised_scores():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        mv.build_map(mv.sample_locations(), suitability={"L1": 85})
    assert any("exceed 1.0" in str(x.message) for x in w)


def test_html_escaping():
    df = pd.DataFrame({"location_id": ["A"], "name": ["<script>x</script>"],
                       "latitude": [15.0], "longitude": [76.0]})
    html = mv.build_map(df).get_root().render()
    assert "&lt;script&gt;x" in html


# ---------------- End-to-end: Streamlit integration (as app.py will call it) ----------------
_APP = """
import streamlit as st
import map_view as mv
import fake_suitability
locations = mv.load_locations("data/locations.csv")
mv.render_map_section(
    locations,
    suitability=fake_suitability.calculate_suitability(locations),
    forage=mv.load_forage("data/flowering_calendar.csv"),
    schedule=mv.load_schedule("results/optimized_schedule.csv"),
    compare_schedule=mv.load_schedule("results/baseline_schedule.csv"))
"""


def test_streamlit_integration_with_team_files():
    """Simulates Day 2: Mansi/Abhigna/Arya/Surya files exist in data/ and results/."""
    from streamlit.testing.v1 import AppTest
    tmp = tempfile.mkdtemp()
    cwd = os.getcwd()
    try:
        os.makedirs(os.path.join(tmp, "data"))
        os.makedirs(os.path.join(tmp, "results"))
        locs = mv.sample_locations().drop(columns="suitability_score")
        locs.to_csv(os.path.join(tmp, "data", "locations.csv"), index=False)
        mv.sample_forage().to_csv(os.path.join(tmp, "data", "flowering_calendar.csv"),
                                  index=False)
        mv.sample_schedule().to_csv(os.path.join(tmp, "results", "optimized_schedule.csv"),
                                    index=False)
        mv.sample_baseline_schedule().to_csv(
            os.path.join(tmp, "results", "baseline_schedule.csv"), index=False)
        # stand-in with the same signature/return shape as Mansi's suitability.calculate_suitability
        with open(os.path.join(tmp, "fake_suitability.py"), "w") as f:
            f.write("def calculate_suitability(df):\n"
                    "    out = df[['location_id']].copy()\n"
                    "    out['suitability_score'] = (df.climate_score + df.landcover_score"
                    " + df.accessibility_score) / 3\n"
                    "    return out\n")
        os.chdir(tmp)
        sys.path.insert(0, tmp)
        at = AppTest.from_string(_APP, default_timeout=60).run()
        assert not at.exception, at.exception
        assert not at.error, [e.value for e in at.error]
        at.radio(key="apiary_map_color").set_value("forage").run()
        at.checkbox(key="apiary_map_cmp").check().run()
        at.select_slider(key="apiary_map_month").set_value(7).run()
        assert not at.exception, at.exception
        assert any("Jul: colonies at" in s.value for s in at.success)
    finally:
        os.chdir(cwd)
        if tmp in sys.path:
            sys.path.remove(tmp)
        shutil.rmtree(tmp, ignore_errors=True)


def test_streamlit_bad_data_shows_error():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(
        "import pandas as pd, map_view as mv\n"
        "mv.render_map_section(pd.DataFrame({'foo': [1]}))\n", default_timeout=60).run()
    assert not at.exception, at.exception
    assert at.error and "missing required columns" in at.error[0].value


# ---------------- The repository's actual shared data files ----------------
def test_repo_data_files():
    """map_view must accept the team's real data/ and results/ files as committed."""
    loc_path = PROJECT_ROOT / "data" / "locations.csv"
    if not loc_path.exists():
        raise unittest.SkipTest("data/locations.csv not present")
    locations = mv.load_locations(str(loc_path))
    kwargs = {}
    forage_path = PROJECT_ROOT / "data" / "flowering_calendar.csv"
    if forage_path.exists():
        kwargs["forage"] = mv.load_forage(str(forage_path))
    sched_path = PROJECT_ROOT / "results" / "optimized_schedule.csv"
    if sched_path.exists():
        kwargs["schedule"] = mv.load_schedule(str(sched_path))
    try:
        from suitability import calculate_suitability
        kwargs["suitability"] = calculate_suitability(locations)
    except (ImportError, AttributeError):
        pass  # suitability.py not implemented on this branch yet
    html = mv.build_map(locations, month=6, **kwargs).get_root().render()
    for loc_id in locations["location_id"]:
        assert loc_id in html
    if "schedule" in kwargs:
        assert "Optimized route" in html


def test_interactive_click_extraction_and_overlays():
    """Verify marker click extraction, foraging radius circle, and initial_location leg."""
    locs = pd.DataFrame({
        "location_id": ["LOC_01", "LOC_02"],
        "name": ["Site A", "Site B"],
        "latitude": [12.42, 13.32],
        "longitude": [75.74, 75.77],
        "suitability_score": [0.81, 0.80],
    })
    # Tooltip click on marker
    assert mv.extract_clicked_location(
        {"last_object_clicked_tooltip": "Site B (LOC_02) — suitability 0.80 [High]"},
        locs,
    ) == "LOC_02"
    # Clicking a route polyline tooltip must not misidentify from the route text
    assert mv.extract_clicked_location(
        {"last_object_clicked_tooltip": "Optimized route — move 1: LOC_02 → LOC_01 (Jan → Feb)"},
        locs,
    ) is None
    # Coordinate fallback click near LOC_01
    assert mv.extract_clicked_location(
        {"last_object_clicked": {"lat": 12.421, "lng": 75.741}},
        locs,
    ) == "LOC_01"
    # Selected marker, foraging radius overlay, and initial_location move leg render cleanly
    html = mv.build_map(
        locs,
        schedule=["LOC_01", "LOC_01"],
        selected_location="LOC_01",
        foraging_radius_km=3.0,
        initial_location="LOC_02",
    ).get_root().render()
    assert "Foraging radius (3.0 km, illustrative)" in html
    assert "initial move: LOC_02" in html


def test_farmer_pins_and_custom_spots_rendering():
    """Verify Green/Blue/Red farmer pins, Apiary Farm vs Relocatable Spot, and 15 km local radius."""
    locs = pd.read_csv(PROJECT_ROOT / "data" / "chikmagaluru_local_locations.csv")
    custom_spots = [
        {
            "spot_id": "USR_01",
            "name": "Farmer 2 Blue Apiary",
            "site_type": "Apiary Farm",
            "farmer_color": "blue",
            "latitude": 13.30,
            "longitude": 75.79,
            "distance_from_home_km": 3.1,
        },
        {
            "spot_id": "USR_02",
            "name": "Farmer 3 Red Spot",
            "site_type": "Relocatable Spot",
            "farmer_color": "red",
            "latitude": 13.36,
            "longitude": 75.82,
            "distance_from_home_km": 7.0,
        },
    ]
    html = mv.build_map(
        locs,
        color_by="farmer",
        custom_spots=custom_spots,
        draft_spot=(13.33, 75.78),
        local_radius_km=15.0,
        home_location="CKM_A",
    ).get_root().render()
    assert "Farmer Pins &amp; Site Types" in html or "Farmer Pins & Site Types" in html
    assert "Farmer 2 Blue Apiary" in html
    assert "Farmer 3 Red Spot" in html
    assert "Local radius (15 km from Home)" in html
    assert "Draft new spot" in html


# Expose the plain test functions to unittest / pytest
class TestMapView(unittest.TestCase):
    pass


for _name, _fn in list(globals().items()):
    if _name.startswith("test_") and callable(_fn):
        setattr(TestMapView, _name, staticmethod(_fn))


if __name__ == "__main__":
    unittest.main(verbosity=2)
