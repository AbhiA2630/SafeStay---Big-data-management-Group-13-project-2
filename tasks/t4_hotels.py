"""Task 4: hotels, prices by booking site, cheapest options. Owner: B.

Output: outputs/t4_hotels.csv   (CONTRACT)
Columns: hotel_key, name, lat, lon, precinct, price_<site>..., cheapest_site, cheapest_price,
         nights, total, retrieved_at
Run:  python -m tasks.t4_hotels --check-in 2027-03-12 --nights 2 --guests 2 --max-price 150
"""
import argparse
from datetime import date, timedelta

import pandas as pd

from common.cache import cached_get, ServiceUnavailable
from common.config import XOTELO_LIST_URL, XOTELO_RATES_URL, XOTELO_LOCATION_KEY, OUT_DIR
from common.geo import precinct_of


def list_hotels(limit=50) -> pd.DataFrame:
    """Xotelo /list -> hotel_key, name, lat, lon. TODO(B): confirm field names on a cached response
    (expected: result.list[].key, .name, .geo.latitude, .geo.longitude) and page with offset."""
    hotels, offset = [], 0
    while len(hotels) < limit:
        data, meta = cached_get("xotelo", XOTELO_LIST_URL,
                                params={"location_key": XOTELO_LOCATION_KEY, "offset": offset, "limit": 30})
        batch = (data.get("result") or {}).get("list") or []
        if not batch:
            break
        for h in batch:
            geo = h.get("geo") or {}
            hotels.append({"hotel_key": h["key"], "name": h["name"],
                           "lat": geo.get("latitude"), "lon": geo.get("longitude")})
        offset += len(batch)
    df = pd.DataFrame(hotels[:limit]).dropna(subset=["lat", "lon"])
    df["precinct"] = [precinct_of(lon, lat) for lat, lon in zip(df.lat, df.lon)]
    return df


def rates(hotel_key, check_in: date, nights: int, live=False):
    """Prices by site for one hotel. Returns (dict site->nightly price, meta)."""
    params = {"hotel_key": hotel_key, "chk_in": check_in.isoformat(),
              "chk_out": (check_in + timedelta(days=nights)).isoformat()}
    data, meta = cached_get("xotelo", XOTELO_RATES_URL, params=params, refresh=live)
    rs = ((data.get("result") or {}).get("rates")) or []
    return {r["name"]: r["rate"] for r in rs if r.get("rate")}, meta   # TODO(B): include tax?


def search_hotels(check_in: date, nights: int, guests: int, max_price: float,
                  limit=50, live=False):
    """Returns (DataFrame per CONTRACT, meta {source, retrieved_at, age_hours, warning})."""
    hotels = list_hotels(limit)
    rows, oldest, any_live, warning = [], None, False, None
    for h in hotels.itertuples():
        try:
            prices, meta = rates(h.hotel_key, check_in, nights, live=live)
        except ServiceUnavailable as e:
            warning = f"Hotel price service unavailable: {e}"
            continue
        if "live_error" in meta:
            warning = "Hotel price service did not answer; showing cached prices."
        any_live |= not meta["from_cache"]
        oldest = max(oldest or 0, meta["age_hours"])
        if not prices:
            continue
        site = min(prices, key=prices.get)
        row = {**h._asdict(), **{f"price_{k}": v for k, v in prices.items()},
               "cheapest_site": site, "cheapest_price": prices[site], "nights": nights,
               "total": prices[site] * nights, "retrieved_at": meta["received_at"]}
        row.pop("Index", None)
        rows.append(row)
    df = pd.DataFrame(rows)
    meta = {"source": "live" if any_live else "cached", "age_hours": oldest, "warning": warning}
    return df, meta


def cheapest_options(df: pd.DataFrame, max_price: float, busy_precincts: set):
    """TODO(B): (cheapest within budget, cheapest within budget NOT in Task 2 top-5 precincts)."""
    raise NotImplementedError


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-in", required=True)
    ap.add_argument("--nights", type=int, default=2)
    ap.add_argument("--guests", type=int, default=2)
    ap.add_argument("--max-price", type=float, default=200)
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args()
    df, meta = search_hotels(date.fromisoformat(a.check_in), a.nights, a.guests, a.max_price, live=a.live)
    df.to_csv(OUT_DIR / "t4_hotels.csv", index=False)
    print(meta, len(df), "hotels")
