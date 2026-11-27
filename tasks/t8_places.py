"""Task 8: places to visit and best precincts for a month. Owner: D.

Outputs: outputs/t8_attractions_<month>.csv, outputs/t8_neighbourhoods_<month>.csv,
         outputs/t8_summary_<month>.md   (>= 2 months)
Run:  python -m tasks.t8_places --month 7 --max-price 200
"""
import argparse

import pandas as pd

from common.cache import cached_post
from common.config import OVERPASS_URL, NYC_BBOX, OUT_DIR, MONTHS
from common.geo import precinct_of, haversine_km
from common.llm import chat
from common.numcheck import check_numbers

S, W, N, E = NYC_BBOX
OVERPASS_QUERY = f"""
[out:json][timeout:90];
(
  nwr["tourism"~"^(museum|gallery|viewpoint|zoo|aquarium|theme_park|attraction)$"]["name"]({S},{W},{N},{E});
  nwr["leisure"="park"]["name"]({S},{W},{N},{E});
);
out center tags;
"""

SYSTEM = """You write short traveler-friendly summaries of places to visit in New York.
Use ONLY numbers from the data given. Say "reported incidents"; never call an area dangerous or safe.
Refer to areas as "Precinct <number> (<name>)". At most 150 words."""


def fetch_attractions() -> pd.DataFrame:
    """Overpass -> name, lat, lon, kind, has_wikipedia, precinct (inside NYC only)."""
    data, meta = cached_post("overpass", OVERPASS_URL, OVERPASS_QUERY)
    rows = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        if not tags.get("name") or lat is None:
            continue
        rows.append({"name": tags["name"], "lat": lat, "lon": lon,
                     "kind": tags.get("tourism") or tags.get("leisure"),
                     "has_wikipedia": bool(tags.get("wikipedia") or tags.get("wikidata"))})
    df = pd.DataFrame(rows).drop_duplicates(subset=["name"])
    df["precinct"] = [precinct_of(lo, la) for la, lo in zip(df.lat, df.lon)]
    return df.dropna(subset=["precinct"])
    # TODO(D): too many small parks? keep parks with wikipedia/wikidata or above a size, document the rule


def attraction_context(attr, hotels, monthly, month):
    """TODO(D): add precinct_avg_incidents (this month, 2022-24 avg), hotels_1km,
    cheapest_hotel, cheapest_price (haversine_km)."""
    raise NotImplementedError


def score_attractions(df) -> pd.DataFrame:
    """TODO(D): own scoring rule, justified in the report. Return top 10."""
    raise NotImplementedError


def score_precincts(attr, hotels, monthly, month, max_price) -> pd.DataFrame:
    """TODO(D): per precinct: n_attractions, avg_incidents, hotels_in_budget, median_price; own rule; top 5."""
    raise NotImplementedError


def places(month: int, max_price: float):
    """Returns (top10_attractions, top5_precincts) - used by the app and the assistant."""
    raise NotImplementedError


def summarise(top10, top5, month):
    payload = "Top attractions:\n" + top10.round(2).to_csv(index=False) + \
              "\nTop precincts:\n" + top5.round(2).to_csv(index=False)
    text, _ = chat(SYSTEM, f"Month: {MONTHS[month - 1]}\n\n{payload}\nWrite the summary.")
    ok, bad = check_numbers(text, payload, allowed={month, 1, 10, 5})
    return (text if ok else None), ok, bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", type=int, required=True)
    ap.add_argument("--max-price", type=float, default=200)
    a = ap.parse_args()
    top10, top5 = places(a.month, a.max_price)
    name = MONTHS[a.month - 1].lower()
    top10.to_csv(OUT_DIR / f"t8_attractions_{name}.csv", index=False)
    top5.to_csv(OUT_DIR / f"t8_neighbourhoods_{name}.csv", index=False)
    text, ok, bad = summarise(top10, top5, a.month)
    (OUT_DIR / f"t8_summary_{name}.md").write_text(
        (text or f"_Summary failed number check: {bad}_") +
        "\n\n_Data: © OpenStreetMap contributors (ODbL); NYPD complaint data; Xotelo prices._\n")
