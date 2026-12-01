"""Task 4 (owner B): hotels, prices by booking site and the cheapest options.
Other tasks read outputs/t4_hotels.csv, so do not rename its columns.
"""
import argparse
from datetime import date, timedelta

import pandas as pd

from common.cache import cached_get, ServiceUnavailable
from common.config import XOTELO_LIST_URL, XOTELO_RATES_URL, XOTELO_LOCATION_KEY, OUT_DIR, MONTHS
from common.geo import precinct_of

PAGE_SIZE = 30            # hotels per /list request
MAX_PAGES = 15            # safety stop so a bad response can never loop forever
MAX_CONSECUTIVE_FAILURES = 3  # stop after this many failed price requests in a row
MAX_DAYS_AHEAD = 330      # about 11 months
TOP_LIST_LABEL = "most"   # marks the "most incidents" rows in Task 2's `list` column

HOTEL_COLUMNS = ["hotel_key", "name", "lat", "lon", "precinct"]


# ---------------------------------------------------------------- hotels
def list_hotels(limit=50) -> pd.DataFrame:
    """Read Xotelo's hotel list page by page until we have `limit` hotels inside a precinct.
    Hotels with no coordinates, repeats and hotels outside every precinct are skipped.
    """
    hotels = []
    seen = set()
    offset = 0
    outside = 0
    for _ in range(MAX_PAGES):
        data, _meta = cached_get("xotelo", XOTELO_LIST_URL,
                                 params={"location_key": XOTELO_LOCATION_KEY,
                                         "offset": offset, "limit": PAGE_SIZE})
        result = data.get("result") or {}
        batch = result.get("list") or []
        if not batch:
            break
        for h in batch:
            key = h.get("key")
            location = h.get("geo") or {}
            lat = location.get("latitude")
            lon = location.get("longitude")
            if not key or key in seen or lat is None or lon is None:
                continue
            seen.add(key)
            lat = float(lat)
            lon = float(lon)
            precinct = precinct_of(lon, lat)      # careful: longitude first, then latitude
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
    """Return ({site name: price per night}, meta) for one hotel; live=True asks Xotelo again.
    `guests` does not change Xotelo's prices, so we do not send it.
    """
    check_out = check_in + timedelta(days=nights)
    params = {"hotel_key": hotel_key, "chk_in": check_in.isoformat(),
              "chk_out": check_out.isoformat(), "currency": "USD"}
    data, meta = cached_get("xotelo", XOTELO_RATES_URL, params=params, refresh=live, timeout=15)
    result = data.get("result") or {}
    prices = {}
    for entry in result.get("rates") or []:
        if not entry.get("rate"):
            continue
        site = entry.get("name") or entry.get("code")
        prices[site] = float(entry["rate"])      # Xotelo returns tax as null, so the price is just "rate"
    return prices, meta


def check_dates(check_in: date, nights: int):
    today = date.today()
    if nights < 1:
        raise ValueError("nights must be at least 1")
    if check_in <= today:
        raise ValueError(f"check-in {check_in} is not in the future; prices exist only for dates that can still be booked")
    if (check_in - today).days > MAX_DAYS_AHEAD:
        raise ValueError(f"check-in {check_in} is more than about 11 months away")


def get_hotel_prices(hotel_key, check_in: date, nights: int, guests: int, live: bool):
    """Return (prices, meta, error) for one hotel without crashing if Xotelo is down.
    With no answer and nothing saved, prices is empty and meta is None.
    """
    try:
        prices, meta = rates(hotel_key, check_in, nights, live=live, guests=guests)
    except ServiceUnavailable as error:
        return {}, None, error
    return prices, meta, None


def build_row(hotel, prices: dict, meta: dict, nights: int, max_price: float) -> dict:
    """Make one row of the results table for a hotel that has at least one price."""
    cheapest_site = min(prices, key=prices.get)
    cheapest_price = prices[cheapest_site]
    row = hotel._asdict()
    for site, price in prices.items():
        row[f"price_{site}"] = price
    row["cheapest_site"] = cheapest_site
    row["cheapest_price"] = cheapest_price
    row["nights"] = nights
    row["total"] = round(cheapest_price * nights, 2)
    row["retrieved_at"] = meta["received_at"]
    row["within_budget"] = cheapest_price <= max_price
    return row


def build_warning(not_checked: int, had_failure: bool, row_answers: list, last_error):
    """Put the warning sentences together, or return None if nothing went wrong."""
    cached_ages = []
    for answer in row_answers:
        if answer["from_cache"]:
            cached_ages.append(answer["age_hours"])

    sentences = []
    if not_checked > 0:
        sentences.append(f"The search stopped early after {MAX_CONSECUTIVE_FAILURES} failed price requests "
                         f"in a row; {not_checked} hotels were not checked.")
    if had_failure and cached_ages:
        sentences.append("The hotel price service did not answer; showing cached prices "
                         f"(oldest is {max(cached_ages):.1f} hours old).")
    elif had_failure and last_error is None:
        sentences.append("The hotel price service did not answer, and there are no cached prices to show.")
    if last_error is not None:
        sentences.append(f"Some hotel prices could not be fetched and are not cached ({last_error}).")

    if not sentences:
        return None
    return " ".join(sentences)


def source_label(all_answers: list) -> str:
    """Say where the answers came from: "live", "cached" or "mixed"."""
    live_count = 0
    for answer in all_answers:
        if not answer["from_cache"]:
            live_count += 1
    if live_count == 0:               # also covers having no answers at all
        return "cached"
    if live_count == len(all_answers):
        return "live"
    return "mixed"


def search_hotels(check_in: date, nights: int, guests: int, max_price: float,
                  limit=50, live=False):
    """Return (table, info) with one row for each hotel that has a price.
    If Xotelo is down it does not crash: it uses saved answers and explains in info["warning"].
    """
    check_dates(check_in, nights)
    try:
        hotels = list_hotels(limit)
    except ServiceUnavailable as e:
        meta = {"source": "none", "age_hours": None, "retrieved_at": None,
                "warning": f"Hotel service unavailable and nothing is cached yet: {e}"}
        return pd.DataFrame(columns=HOTEL_COLUMNS), meta

    rows = []
    row_answers = []      # the answer behind each row, used for ages and times
    all_answers = []      # every answer, including ones with no price
    failures_in_a_row = 0
    had_failure = False
    last_error = None     # set when a hotel had no answer and nothing cached
    not_checked = 0

    for number, hotel in enumerate(hotels.itertuples(index=False), start=1):
        ask_live = live and not had_failure       # after one failure, use cached prices
        prices, answer, error = get_hotel_prices(hotel.hotel_key, check_in, nights, guests, ask_live)

        if answer is not None:
            all_answers.append(answer)
        else:
            last_error = error

        if prices:
            rows.append(build_row(hotel, prices, answer, nights, max_price))
            row_answers.append(answer)

        if answer is None or "live_error" in answer:
            had_failure = True
            failures_in_a_row += 1
        elif not answer["from_cache"]:
            failures_in_a_row = 0     # only a live answer resets this; a cache read never asked Xotelo

        if failures_in_a_row >= MAX_CONSECUTIVE_FAILURES:
            not_checked = len(hotels) - number
            break

    ages = [answer["age_hours"] for answer in row_answers]
    times = [answer["received_at"] for answer in row_answers]
    meta = {"source": source_label(all_answers),
            "age_hours": max(ages, default=None),          # age of the OLDEST price shown
            "retrieved_at": min(times, default=None),
            "outside_city_skipped": hotels.attrs.get("outside_city", 0),
            "warning": build_warning(not_checked, had_failure, row_answers, last_error)}
    return pd.DataFrame(rows), meta


# ---------------------------------------------------------------- cheapest options
def cheapest_options(df: pd.DataFrame, max_price: float, busy_precincts: set):
    """Return (cheapest hotel within budget, cheapest one outside the busy precincts).
    Either can be None, and a price tie goes to the first name alphabetically.
    """
    if df.empty:
        return None, None
    in_budget = df[df["cheapest_price"] <= max_price]
    if in_budget.empty:
        return None, None
    in_budget = in_budget.sort_values(["cheapest_price", "name"])
    busy = {int(p) for p in busy_precincts}
    is_busy = in_budget["precinct"].astype(int).isin(busy)
    calm = in_budget[~is_busy]                     # ~ means "not"
    if calm.empty:
        return in_budget.iloc[0], None
    return in_budget.iloc[0], calm.iloc[0]


def busy_precincts_from_t2(month: int) -> set:
    """Return the precincts on Task 2's "most incidents" list for this month."""
    path = OUT_DIR / f"t2_outlook_{MONTHS[month - 1].lower()}.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found - run python -m tasks.t2_outlook --month {month} first")
    t2 = pd.read_csv(path)
    list_names = t2["list"].astype(str).str.lower()
    is_top = list_names.str.contains(TOP_LIST_LABEL)
    return {int(p) for p in t2.loc[is_top, "precinct"]}


def describe(row):
    """Turn one result row into a readable line, or "none" if there is no row."""
    if row is None:
        return "none"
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
    args = ap.parse_args(argv)
    check_in = date.fromisoformat(args.check_in)
    df, meta = search_hotels(check_in, args.nights, args.guests, args.max_price,
                             limit=args.limit, live=args.live)
    print(meta, len(df), "hotels with prices")
    if df.empty:
        print("No prices found; kept the existing t4_hotels.csv, which may be for different dates.")
        return

    df.to_csv(OUT_DIR / "t4_hotels.csv", index=False)
    busy = set()
    if args.month:
        busy = busy_precincts_from_t2(args.month)
    cheapest, cheapest_calm = cheapest_options(df, args.max_price, busy)
    print("Cheapest within budget:", describe(cheapest))
    if args.month:
        print(f"Cheapest within budget outside the top-5 precincts for month {args.month} {sorted(busy)}:",
              describe(cheapest_calm))


if __name__ == "__main__":
    main()
