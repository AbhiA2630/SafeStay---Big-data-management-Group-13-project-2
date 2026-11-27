"""Task 4: nearby alternatives within 2 km. Owner: B.

Output: outputs/t4_nearby.csv  (for >= 2 chosen hotels)
Run:  python -m tasks.t4_nearby --hotel-key <key> [--hotel-key <key2>]
"""
import argparse

import pandas as pd

from common.config import OUT_DIR
from common.geo import haversine_km


def nearby(hotels: pd.DataFrame, hotel_key: str, km: float = 2.0) -> pd.DataFrame:
    """Every other hotel within km: name, cheapest_price, cheapest_site, distance_km, precinct.
    Sorted cheapest first."""
    me = hotels.loc[hotels.hotel_key == hotel_key].iloc[0]
    others = hotels[hotels.hotel_key != hotel_key].copy()
    others["distance_km"] = [haversine_km(me.lat, me.lon, la, lo) for la, lo in zip(others.lat, others.lon)]
    out = others[others.distance_km <= km].sort_values("cheapest_price")
    out.insert(0, "chosen_hotel", me["name"])
    return out[["chosen_hotel", "name", "cheapest_price", "cheapest_site", "distance_km", "precinct"]]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hotel-key", action="append", required=True)
    keys = ap.parse_args().hotel_key
    hotels = pd.read_csv(OUT_DIR / "t4_hotels.csv")
    pd.concat([nearby(hotels, k) for k in keys]).round(3).to_csv(OUT_DIR / "t4_nearby.csv", index=False)
