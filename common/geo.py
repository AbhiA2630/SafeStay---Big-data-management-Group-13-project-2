"""Our own geometry: ray casting and haversine (required, no shapely/geopy). Owner: B.

GeoJSON coordinates are [lon, lat]. Precincts can be MultiPolygons, and polygons can have holes.

Usage:
from common.geo import precinct_of, haversine_km
p = precinct_of(lon=-73.9855, lat=40.7580) # -> a precinct number, or None if outside every precinct
"""
import json
import math
from functools import lru_cache

from .config import PRECINCTS_GEOJSON

EARTH_RADIUS_KM = 6371.0

# The NYC export has used different names for the precinct field over time; we accept any of these.
PRECINCT_KEYS = ("precinct", "precinct_number", "precinct_num", "pct", "pct_cd")


def point_in_ring(lon, lat, ring):
    """Ray casting: cast a ray to the right of the point, count edge crossings.
    An odd number of crossings means the point is inside."""
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat):  # edge straddles the ray's height (also skips horizontal edges)
            x_cross = xi + (lat - yi) * (xj - xi) / (yj - yi)
            if lon < x_cross:
                inside = not inside
        j = i
    return inside


def point_in_polygon(lon, lat, polygon):
    """polygon = [outer_ring, hole1, hole2, ...]"""
    if not point_in_ring(lon, lat, polygon[0]):
        return False
    return not any(point_in_ring(lon, lat, hole) for hole in polygon[1:])


def point_in_geometry(lon, lat, geometry):
    if geometry["type"] == "Polygon":
        return point_in_polygon(lon, lat, geometry["coordinates"])
    if geometry["type"] == "MultiPolygon":
        return any(point_in_polygon(lon, lat, poly) for poly in geometry["coordinates"])
    raise ValueError(f"unsupported geometry type: {geometry['type']}")


def _bbox(geometry):
    polys = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    xs = [p[0] for poly in polys for p in poly[0]]
    ys = [p[1] for poly in polys for p in poly[0]]
    return min(xs), min(ys), max(xs), max(ys)


def _precinct_number(props):
    lowered = {str(k).lower(): v for k, v in props.items()}
    for key in PRECINCT_KEYS:
        if lowered.get(key) not in (None, ""):
            return int(float(lowered[key]))
    raise KeyError(f"no precinct number in feature properties {sorted(props)}; "
                   f"add the right name to PRECINCT_KEYS in common/geo.py")


@lru_cache(maxsize=1)
def load_precincts():
    """-> list of (precinct_number, geometry, bbox)."""
    gj = json.loads(PRECINCTS_GEOJSON.read_text())
    out = []
    for f in gj["features"]:
        if not f.get("geometry"):
            continue
        out.append((_precinct_number(f["properties"]), f["geometry"], _bbox(f["geometry"])))
    return out


def precinct_of(lon, lat):
    """Precinct number containing the point, or None. Skips polygons whose bounding box misses."""
    if lon is None or lat is None or lon != lon or lat != lat:  # None or NaN
        return None
    for num, geom, (x0, y0, x1, y1) in load_precincts():
        if x0 <= lon <= x1 and y0 <= lat <= y1 and point_in_geometry(lon, lat, geom):
            return num
    return None


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in km. Note the argument order: lat, lon, lat, lon."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))
