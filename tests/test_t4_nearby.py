"""Tests for tasks/t4_nearby.py. Run from the repo root:  python -m pytest tests/test_t4_nearby.py -q"""
import pandas as pd
import pytest

from tasks import t4_nearby as nb

# ~0.009 degrees of latitude is about 1 km
HOTELS = pd.DataFrame([
    {"hotel_key": "a", "name": "Alpha Inn",   "lat": 40.7500, "lon": -73.9900, "precinct": 14, "cheapest_price": 200.0, "cheapest_site": "Booking.com"},
    {"hotel_key": "b", "name": "Beta Suites", "lat": 40.7590, "lon": -73.9900, "precinct": 18, "cheapest_price": 150.0, "cheapest_site": "Agoda"},   # ~1.0 km
    {"hotel_key": "c", "name": "Gamma Hotel", "lat": 40.7500, "lon": -73.9680, "precinct": 14, "cheapest_price": 150.0, "cheapest_site": "Trip.com"}, # ~1.9 km
    {"hotel_key": "d", "name": "Delta Lodge", "lat": 40.7800, "lon": -73.9900, "precinct": 20, "cheapest_price": 90.0,  "cheapest_site": "Agoda"},   # ~3.3 km
    {"hotel_key": "e", "name": "Echo House",  "lat": 40.7510, "lon": -73.9900, "precinct": 14, "cheapest_price": None,  "cheapest_site": None},      # no price
])


@pytest.fixture(autouse=True)
def names(monkeypatch):
    monkeypatch.setattr(nb, "precinct_names", lambda: {14: "Midtown South", 18: "Midtown North"})


def test_within_2km_sorted_cheapest_first():
    out = nb.nearby(HOTELS, "a")
    assert list(out["name"]) == ["Beta Suites", "Gamma Hotel"]      # tie at 150 -> nearer first
    assert (out["distance_km"] <= 2.0).all() and out["distance_km"].is_monotonic_increasing
    assert list(out.columns) == nb.OUT_COLUMNS
    assert set(out["chosen_hotel"]) == {"Alpha Inn"}


def test_excludes_self_far_and_unpriced():
    names_ = set(nb.nearby(HOTELS, "a")["name"])
    assert "Alpha Inn" not in names_ and "Delta Lodge" not in names_ and "Echo House" not in names_


def test_radius_option():
    assert list(nb.nearby(HOTELS, "a", km=1.2)["name"]) == ["Beta Suites"]
    assert len(nb.nearby(HOTELS, "a", km=5)) == 2 + 1               # Delta now included


def test_precinct_names_and_missing_name():
    out = nb.nearby(HOTELS, "a")
    assert list(out["precinct_name"]) == ["Midtown North", "Midtown South"]
    out = nb.nearby(HOTELS, "a", km=5)
    assert pd.isna(out.loc[out["name"] == "Delta Lodge", "precinct_name"].iloc[0])   # no name on file -> blank


def test_find_by_name_and_errors():
    assert nb.nearby(HOTELS, "alpha")["chosen_hotel"].iloc[0] == "Alpha Inn"   # case-insensitive part of name
    with pytest.raises(KeyError):
        nb.nearby(HOTELS, "nope")
    with pytest.raises(ValueError):
        nb.nearby(HOTELS, "ta")       # part of two names (Beta, Delta) -> must be more specific


def test_load_hotels_missing_file(tmp_path):
    with pytest.raises(SystemExit, match="not found"):
        nb.load_hotels(tmp_path / "t4_hotels.csv")


@pytest.mark.parametrize("content", ["", "\n", "hotel_key,name,lat,lon,precinct,cheapest_price\n"])
def test_load_hotels_empty_file(tmp_path, content):
    p = tmp_path / "t4_hotels.csv"
    p.write_text(content)
    with pytest.raises(SystemExit, match="has no hotels"):
        nb.load_hotels(p)


def test_load_hotels_reads_results(tmp_path):
    p = tmp_path / "t4_hotels.csv"
    HOTELS.to_csv(p, index=False)
    assert list(nb.load_hotels(p)["hotel_key"]) == list("abcde")


def test_nothing_nearby_gives_empty_table():
    out = nb.nearby(HOTELS, "d")
    assert out.empty and list(out.columns) == nb.OUT_COLUMNS
