"""Prepare the official precinct file consumed by common.geo on the demo laptop."""
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from common.cache import cached_get
from common.config import PRECINCTS_GEOJSON, RAW_DIR
from common.env import get_key
from common.geo import load_precincts

BOUNDARY_URL = "https://data.cityofnewyork.us/resource/y76i-bdw7.json"


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as f:
        temporary = Path(f.name)
        try:
            json.dump(value, f, ensure_ascii=False, separators=(",", ":"))
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def check_features(collection, known_codes):
    if collection.get("type") != "FeatureCollection":
        raise ValueError("Expected a NYC precinct GeoJSON FeatureCollection.")
    codes = set()
    for f in collection["features"]:
        code = int(float(f["properties"]["precinct"]))
        geom = f["geometry"]
        if code in codes or geom["type"] not in ("Polygon", "MultiPolygon") or not geom["coordinates"]:
            raise ValueError(f"Invalid or duplicate geometry for precinct {code}.")
        codes.add(code)
    # The 116th split from existing commands in December 2024. Older complete
    # boundaries still cover that part of the city for this membership-only test.
    missing = set(known_codes) - {116} - codes
    if missing:
        raise ValueError(f"Boundary file is missing precincts {sorted(missing)}.")


def city_boundaries(known_codes):
    path = Path(PRECINCTS_GEOJSON)
    receipt_path = Path(RAW_DIR) / "safestay_precinct_boundary_source.json"
    if not path.exists():
        print("Fetching the official NYC police precinct polygons...", flush=True)
        token = get_key("SOCRATA_APP_TOKEN", required=False)
        rows, meta = cached_get(
            "nypd", BOUNDARY_URL, params={"$select": "precinct,the_geom", "$order": "precinct", "$limit": 500},
            headers={"X-App-Token": token} if token else {}, timeout=120)
        if not isinstance(rows, list) or not rows or len(rows) >= 500:
            raise ValueError("Expected one complete page of precinct boundaries.")
        collection = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"precinct": row["precinct"]}, "geometry": row["the_geom"]}
            for row in rows]}
        check_features(collection, known_codes)
        write_json(path, collection)
        write_json(receipt_path, {"url": BOUNDARY_URL, "received_at": meta["received_at"],
                                  "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    else:
        check_features(json.loads(path.read_text(encoding="utf-8")), known_codes)

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    source = json.loads(receipt_path.read_text()) if receipt_path.is_file() else {}
    if source.get("sha256") == digest and source.get("received_at"):
        source_info = f"Boundary response received {source['received_at']}."
    else:
        stamp = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
        source_info = f"Team-supplied precinct polygons. File modified {stamp}. Original retrieval time unrecorded."
    load_precincts.cache_clear()
    boxes = [entry[2] for entry in load_precincts()]
    bbox = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
    return bbox, source_info
