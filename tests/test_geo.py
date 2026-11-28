"""Tests for common/geo.py using small made-up shapes (no real data needed).
Run from the repo root:  python -m pytest tests/test_geo.py -q
"""
import json

import pytest

from common import geo

SQUARE = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]
HOLE = [[1, 1], [3, 1], [3, 3], [1, 3], [1, 1]]


def test_point_in_ring_inside_and_outside():
    assert geo.point_in_ring(2, 2, SQUARE)
    assert not geo.point_in_ring(5, 2, SQUARE)
    assert not geo.point_in_ring(-1, 2, SQUARE)
    assert not geo.point_in_ring(2, 5, SQUARE)


def test_concave_polygon():
    # an "L" shape: the notch at the top right is outside
    ell = [[0, 0], [4, 0], [4, 2], [2, 2], [2, 4], [0, 4], [0, 0]]
    assert geo.point_in_ring(1, 3, ell)
    assert geo.point_in_ring(3, 1, ell)
    assert not geo.point_in_ring(3, 3, ell)


def test_polygon_with_hole():
    poly = [SQUARE, HOLE]
    assert geo.point_in_polygon(0.5, 0.5, poly)
    assert not geo.point_in_polygon(2, 2, poly)  # inside the hole


def test_multipolygon():
    g = {"type": "MultiPolygon",
         "coordinates": [[SQUARE], [[[10, 10], [12, 10], [12, 12], [10, 12], [10, 10]]]]}
    assert geo.point_in_geometry(11, 11, g)
    assert geo.point_in_geometry(2, 2, g)
    assert not geo.point_in_geometry(7, 7, g)


def test_unsupported_geometry():
    with pytest.raises(ValueError):
        geo.point_in_geometry(0, 0, {"type": "Point", "coordinates": [0, 0]})


def test_haversine_basics():
    assert geo.haversine_km(40.7, -74.0, 40.7, -74.0) == 0
    # one degree of latitude is about 111.2 km
    assert geo.haversine_km(40.0, -74.0, 41.0, -74.0) == pytest.approx(111.19, abs=0.1)
    # symmetric
    a = geo.haversine_km(40.75, -73.99, 40.69, -74.04)
    b = geo.haversine_km(40.69, -74.04, 40.75, -73.99)
    assert a == pytest.approx(b)
    # one degree of longitude at 40.7 N is smaller than at the equator
    assert geo.haversine_km(40.7, -74.0, 40.7, -73.0) < 111.19


@pytest.fixture
def fake_geojson(tmp_path, monkeypatch):
    gj = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"Precinct": "14.0"},
         "geometry": {"type": "Polygon", "coordinates": [SQUARE, HOLE]}},
        {"type": "Feature", "properties": {"precinct": 18},
         "geometry": {"type": "Polygon",
                      "coordinates": [[[10, 10], [12, 10], [12, 12], [10, 12], [10, 10]]]}},
        {"type": "Feature", "properties": {"precinct": 99}, "geometry": None},
    ]}
    p = tmp_path / "precincts.geojson"
    p.write_text(json.dumps(gj))
    monkeypatch.setattr(geo, "PRECINCTS_GEOJSON", p)
    geo.load_precincts.cache_clear()
    yield
    geo.load_precincts.cache_clear()


def test_precinct_of(fake_geojson):
    assert geo.precinct_of(0.5, 0.5) == 14      # property key "Precinct", value "14.0"
    assert geo.precinct_of(11, 11) == 18
    assert geo.precinct_of(2, 2) is None        # in the hole
    assert geo.precinct_of(50, 50) is None      # outside everything
    assert geo.precinct_of(None, 1) is None
    assert geo.precinct_of(float("nan"), 1) is None


def test_missing_precinct_property(tmp_path, monkeypatch):
    p = tmp_path / "bad.geojson"
    p.write_text(json.dumps({"features": [{"properties": {"name": "x"},
                                           "geometry": {"type": "Polygon", "coordinates": [SQUARE]}}]}))
    monkeypatch.setattr(geo, "PRECINCTS_GEOJSON", p)
    geo.load_precincts.cache_clear()
    with pytest.raises(KeyError):
        geo.load_precincts()
    geo.load_precincts.cache_clear()
