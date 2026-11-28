"""Task 4: hotels, prices by booking site, cheapest options. Owner: B.

Output: outputs/t4_hotels.csv (CONTRACT - other tasks read it, do not rename columns)
Columns: hotel_key, name, lat, lon, precinct, price_<site>..., cheapest_site, cheapest_price,
nights, total, retrieved_at, within_budget
Run: python -m tasks.t4_hotels --check-in 2027-03-12 --nights 2 --guests 2 --max-price 150 [--month 3] [--limit 20] [--live]
"""
import argparse
from datetime import date, timedelta

import pandas as pd

from common.cache import cached_get, ServiceUnavailable
from common.config import XOTELO_LIST_URL, XOTELO_RATES_URL, XOTELO_LOCATION_KEY, OUT_DIR, MONTHS
from common.geo import precinct_of

PAGE_SIZE = 30            # hotels per /list request
MAX_PAGES = 15            # safety stop so a bad response can never loop forever
MAX_CONSECUTIVE_FAILURES = 3  # stop asking for prices after this many failed requests in a row
MAX_DAYS_AHEAD = 330      # "within about 11 months": prices exist only for dates that can still be booked
INCLUDE_TAX = False       # Xotelo returned tax=null in every check, so this changes nothing today. Show prices as "as quoted by Xotelo".
TOP_LIST_LABEL = "most"   # text in Task 2's `list` column that marks the "most incidents" rows (agree with Task 2 owner)

HOTEL_COLUMNS = ["hotel_key", "name", "lat", "lon", "precinct"]


# ---------------------------------------------------------------- hotels
def list_hotels(limit=50) -> pd.DataFrame:
    """Xotelo /list -> hotel_key, name, lat, lon, precinct.

    Pages through the list (offset += what we got) until we hold `limit` hotels that have
    coordinates AND fall inside a precinct. Hotels without coordinates, duplicates, and hotels
    outside every precinct are skipped; the number outside is kept in df.attrs["outside_city"].
    """
    hotels, seen, offset, outside = [], set(), 0, 0
    for _ in range(MAX_PAGES):
        data, _meta = cached_get("xotelo", XOTELO_LIST_URL,
                                 params={"location_key": XOTELO_LOCATION_KEY,
                                         "offset": offset, "limit": PAGE_SIZE})
        result = data.get("result") or {}
        batch = result.get("list") or []
        if not batch:
            break
        for h in batch:
            key, geo = h.get("key"), h.get("geo") or {}
            lat, lon = geo.get("latitude"), geo.get("longitude")
            if not key or key in seen or lat is None or lon is None:
                continue
            seen.add(key)
            lat, lon = float(lat), float(lon)
            precinct = precinct_of(lon, lat)      # our own ray casting; NB argument order is (lon, lat)
            if precinct is None:
                outside += 1
                continue
            hotels.append({"hotel_key": key, "name": h.get("name"), "lat": lat, "lon": lon,
                           "precinct": precinct})
            if len(hotels) >= limit:
                break
        if len(hotels) >= limit:
            break
        offset += len(batch)
        total = result.get("total_count")
        if total is not None and offset >= total:
            break
    df = pd.DataFrame(hotels, columns=HOTEL_COLUMNS)
    df.attrs["outside_city"] = outside
    return df


# ---------------------------------------------------------------- prices
def rates(hotel_key, check_in: date, nights: int, live=False, guests: int = 2):
    """Prices by booking site for one hotel -> ({site name: nightly price}, meta).

    Checked against the live API (27 Nov 2026): `rate` is a per-night price (3 nights quoted
    lower than 1 night, so it is not a stay total), `tax` is null, and the guest count does
    NOT change the price (1 and 2 adults gave identical answers). So `guests` is accepted
    for the caller's convenience but is not sent: sending it would only create extra cache
    entries and extra calls to a free shared service.

    live=True forces a fresh API call (cache is used only if that call fails, and meta then
    carries "live_error").
    """
    params = {"hotel_key": hotel_key, "chk_in": check_in.isoformat(),
              "chk_out": (check_in + timedelta(days=nights)).isoformat(),
              "currency": "USD"}
    data, meta = cached_get("xotelo", XOTELO_RATES_URL, params=params, refresh=live, timeout=15)
    out = {}
    for r in (data.get("result") or {}).get("rates") or []:
        if not r.get("rate"):
            continue
        price = float(r["rate"]) + (float(r.get("tax") or 0) if INCLUDE_TAX else 0)
        out[r.get("name") or r.get("code")] = price
    return out, meta


def check_dates(check_in: date, nights: int):
    today = date.today()
    if nights < 1:
        raise ValueError("nights must be at least 1")
    if check_in <= today:
        raise ValueError(f"check-in {check_in} is not in the future; prices exist only for dates that can still be booked")
    if (check_in - today).days > MAX_DAYS_AHEAD:
        raise ValueError(f"check-in {check_in} is more than about 11 months away")


def search_hotels(check_in: date, nights: int, guests: int, max_price: float,
                  limit=50, live=False):
    """Returns (DataFrame per CONTRACT, meta {source, retrieved_at, age_hours, warning, ...}).

    One row per hotel that has at least one price. `within_budget` marks cheapest_price <= max_price.
    Never raises because a service is down: it returns what the cache has and says so in meta["warning"].
    """
    check_dates(check_in, nights)
    try:
        hotels = list_hotels(limit)
    except ServiceUnavailable as e:
        meta = {"source": "none", "age_hours": None, "retrieved_at": None,
                "warning": f"Hotel service unavailable and nothing is cached yet: {e}"}
        return pd.DataFrame(columns=HOTEL_COLUMNS), meta

    rows, ages, received, any_live, any_cached = [], [], [], False, False
    cached_ages, failures, any_failed, uncached_error, not_checked = [], 0, False, None, 0
    use_live = live
    for i, h in enumerate(hotels.itertuples(index=False)):
        try:
            prices, meta = rates(h.hotel_key, check_in, nights, live=use_live, guests=guests)
        except ServiceUnavailable as e:
            prices, meta, uncached_error = {}, None, e
        if meta is None or "live_error" in meta:
            failures += 1
            any_failed = True
            use_live = False               # after one live failure, take cached prices where we have them
        elif not meta["from_cache"]:
            failures = 0                   # only a live answer resets the count; a cache read never asked
        if meta is not None:
            if meta["from_cache"]:
                any_cached = True
            else:
                any_live = True
        if prices:                         # skip hotels with no price for these dates
            site = min(prices, key=prices.get)
            row = h._asdict()
            row.update({f"price_{k}": v for k, v in prices.items()})
            row.update({"cheapest_site": site, "cheapest_price": prices[site], "nights": nights,
                        "total": round(prices[site] * nights, 2), "retrieved_at": meta["received_at"],
                        "within_budget": prices[site] <= max_price})
            rows.append(row)
            ages.append(meta["age_hours"])
            received.append(meta["received_at"])
            if meta["from_cache"]:
                cached_ages.append(meta["age_hours"])
        if failures >= MAX_CONSECUTIVE_FAILURES:
            not_checked = len(hotels) - i - 1
            break

    warnings = []
    if not_checked:
        warnings.append(f"The search stopped early after {MAX_CONSECUTIVE_FAILURES} failed price requests "
                        f"in a row; {not_checked} hotels were not checked.")
    if any_failed and cached_ages:
        warnings.append("The hotel price service did not answer; showing cached prices "
                        f"(oldest is {max(cached_ages):.1f} hours old).")
    elif any_failed and uncached_error is None:
        warnings.append("The hotel price service did not answer, and there are no cached prices to show.")
    if uncached_error is not None:
        warnings.append(f"Some hotel prices could not be fetched and are not cached ({uncached_error}).")

    df = pd.DataFrame(rows)
    meta = {"source": "live" if any_live and not any_cached else ("mixed" if any_live else "cached"),
            "age_hours": max(ages) if ages else None,          # age of the OLDEST price shown
            "retrieved_at": min(received) if received else None,
            "outside_city_skipped": hotels.attrs.get("outside_city", 0),
            "warning": " ".join(warnings) or None}
    return df, meta


# ---------------------------------------------------------------- cheapest options
def cheapest_options(df: pd.DataFrame, max_price: float, busy_precincts: set):
    """Returns (cheapest within budget, cheapest within budget outside busy_precincts).

    Each is a row (pandas Series) or None if nothing qualifies. busy_precincts = the Task 2
    "most incidents" top-5 precinct numbers for the chosen month. Ties go to the alphabetically first name.
    """
    if df.empty:
        return None, None
    ok = df[df["cheapest_price"] <= max_price].sort_values(["cheapest_price", "name"])
    if ok.empty:
        return None, None
    busy = {int(p) for p in busy_precincts}
    calm = ok[~ok["precinct"].astype(int).isin(busy)]
    return ok.iloc[0], (calm.iloc[0] if not calm.empty else None)


def busy_precincts_from_t2(month: int) -> set:
    """Precincts in Task 2's 'most incidents' list for this month (reads outputs/t2_outlook_<month>.csv)."""
    path = OUT_DIR / f"t2_outlook_{MONTHS[month - 1].lower()}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found - run python -m tasks.t2_outlook --month {month} first")
    t2 = pd.read_csv(path)
    mask = t2["list"].astype(str).str.lower().str.contains(TOP_LIST_LABEL)
    return {int(p) for p in t2.loc[mask, "precinct"]}


def _describe(row):
    return (f"{row['name']} (precinct {int(row['precinct'])}): ${row['cheapest_price']:.2f}/night on "
            f"{row['cheapest_site']}, ${row['total']:.2f} total for {int(row['nights'])} nights")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-in", required=True)
    ap.add_argument("--nights", type=int, default=2)
    ap.add_argument("--guests", type=int, default=2)
    ap.add_argument("--max-price", type=float, default=200)
    ap.add_argument("--month", type=int, help="month (1-12) whose Task 2 top-5 precincts to avoid")
    ap.add_argument("--limit", type=int, default=50, help="how many hotels (use ~20 for the live demo)")
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args(argv)
    df, meta = search_hotels(date.fromisoformat(a.check_in), a.nights, a.guests, a.max_price,
                             limit=a.limit, live=a.live)
    print(meta, len(df), "hotels with prices")
    if df.empty:
        print("No prices found; kept the existing t4_hotels.csv, which may be for different dates.")
    else:
        df.to_csv(OUT_DIR / "t4_hotels.csv", index=False)
        busy = busy_precincts_from_t2(a.month) if a.month else set()
        cheapest, cheapest_calm = cheapest_options(df, a.max_price, busy)
        print("Cheapest within budget:", _describe(cheapest) if cheapest is not None else "none")
        if a.month:
            print(f"Cheapest within budget outside the top-5 precincts for month {a.month} {sorted(busy)}:",
                  _describe(cheapest_calm) if cheapest_calm is not None else "none")


if __name__ == "__main__":
    main()
