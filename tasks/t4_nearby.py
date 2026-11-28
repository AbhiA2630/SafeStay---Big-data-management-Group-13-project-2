"""Task 4: nearby alternatives within 2 km. Owner: B.

Output: outputs/t4_nearby.csv (for >= 2 chosen hotels)
Columns: chosen_hotel, name, cheapest_price, cheapest_site, distance_km, precinct, precinct_name
Run: python -m tasks.t4_nearby --hotel-key <key> --hotel-key <key2>
 or: python -m tasks.t4_nearby --hotel-name "Pod 51" --hotel-name "Hilton"   (part of the name is enough)
"""
import argparse

import pandas as pd

from common.config import OUT_DIR, PRECINCT_NAMES_CSV
from common.geo import haversine_km

OUT_COLUMNS = ["chosen_hotel", "name", "cheapest_price", "cheapest_site",
               "distance_km", "precinct", "precinct_name"]


def precinct_names() -> dict:
    """{precinct number: readable name} from data/precinct_names.csv; {} if the file is missing."""
    try:
        df = pd.read_csv(PRECINCT_NAMES_CSV)
    except FileNotFoundError:
        return {}
    return dict(zip(df["precinct"].astype(int), df["precinct_name"]))


def load_hotels(path) -> pd.DataFrame:
    """Read the hotel search results; exit with a clear message if there are none."""
    try:
        hotels = pd.read_csv(path)
    except FileNotFoundError:
        raise SystemExit(f"{path} not found. Run python -m tasks.t4_hotels first.")
    except pd.errors.EmptyDataError:
        hotels = pd.DataFrame()
    if hotels.empty:
        raise SystemExit(f"{path} has no hotels. Run python -m tasks.t4_hotels again "
                         "with a search that returns prices.")
    return hotels


def find_hotel(hotels: pd.DataFrame, text: str) -> pd.Series:
    """The hotel whose hotel_key equals `text`, else the single hotel whose name contains `text`."""
    exact = hotels[hotels["hotel_key"] == text]
    if len(exact):
        return exact.iloc[0]
    found = hotels[hotels["name"].astype(str).str.contains(text, case=False, regex=False)]
    if found.empty:
        raise KeyError(f"no hotel with key or name matching {text!r}")
    if len(found) > 1:
        raise ValueError(f"{text!r} matches {len(found)} hotels, be more specific: "
                         + "; ".join(found["name"].head(5)))
    return found.iloc[0]


def nearby(hotels: pd.DataFrame, hotel_key: str, km: float = 2.0) -> pd.DataFrame:
    """Every other hotel within `km` of the chosen one (haversine), cheapest first.

    `hotel_key` may also be part of the hotel's name. Hotels without a price are left out.
    Ties on price are ordered by distance.
    """
    me = find_hotel(hotels, hotel_key)
    others = hotels[(hotels["hotel_key"] != me["hotel_key"]) & hotels["cheapest_price"].notna()].copy()
    others["distance_km"] = [haversine_km(me["lat"], me["lon"], la, lo)
                             for la, lo in zip(others["lat"], others["lon"])]
    out = others[others["distance_km"] <= km].sort_values(["cheapest_price", "distance_km"])
    names = precinct_names()
    out["precinct_name"] = [names.get(int(p)) if pd.notna(p) else None for p in out["precinct"]]
    out.insert(0, "chosen_hotel", me["name"])
    return out[OUT_COLUMNS]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hotel-key", action="append", default=[], help="hotel_key from t4_hotels.csv")
    ap.add_argument("--hotel-name", action="append", default=[], help="part of a hotel name")
    ap.add_argument("--km", type=float, default=2.0)
    a = ap.parse_args()
    chosen = a.hotel_key + a.hotel_name
    if not chosen:
        ap.error("give at least one --hotel-key or --hotel-name (two or more for the Task 4 output)")
    hotels = load_hotels(OUT_DIR / "t4_hotels.csv")
    frames = [nearby(hotels, c, a.km) for c in chosen]
    pd.concat(frames).round(3).to_csv(OUT_DIR / "t4_nearby.csv", index=False)
    for c, f in zip(chosen, frames):
        print(f"{c}: {len(f)} hotels within {a.km} km")
