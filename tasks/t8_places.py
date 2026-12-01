"""Task 8: places to visit and best precincts for a month. Owner: D.

Outputs: outputs/t8_attractions_<month>.csv, outputs/t8_neighbourhoods_<month>.csv,
         outputs/t8_summary_<month>.md   (>= 2 months)
Run:  python -m tasks.t8_places --month 7 --max-price 200
"""
import argparse

import pandas as pd

from common.cache import cached_post
from common.config import OVERPASS_URL, NYC_BBOX, OUT_DIR, MONTHS, EXCLUDED_PRECINCTS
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

    # Convert the OpenStreetMap results into a DataFrame
    df = pd.DataFrame(rows)

    # Handle an empty API response
    if df.empty:
        return pd.DataFrame(columns=[
            "name", "lat", "lon", "kind",
            "has_wikipedia", "precinct"
        ])

    # Remove duplicate attraction names
    df = df.drop_duplicates(subset=["name"])

    # Keep all non-park attractions.
    # Keep parks only if they have a Wikipedia/Wikidata reference.
    df = df[
        (df["kind"] != "park") |
        (df["has_wikipedia"])
    ].copy()

    # Assign each remaining attraction to an NYC precinct
    df["precinct"] = [
        precinct_of(lo, la)
        for la, lo in zip(df.lat, df.lon)
    ]

    # Exclude attractions outside the mapped NYC precincts
    return df.dropna(subset=["precinct"])


def attraction_context(attr, hotels, monthly, month):
    """
    Add historical incident statistics and nearby hotel
    information to each attraction.
    """

    result = attr.copy()

    # Select the requested month from 2022-2024
    selected = monthly[
        (monthly["month"] == month) &
        (monthly["year"].between(2022, 2024))
    ]

    # Average incident counts for each precinct
    avg_incidents = (
        selected.groupby("precinct")["total"]
        .mean()
        .rename("precinct_avg_incidents")
    )

    # Match each attraction to its precinct's average
    result = result.join(avg_incidents, on="precinct")

    nearby_counts = []
    cheapest_names = []
    cheapest_prices = []

    hotels = hotels.copy()
    hotels["cheapest_price"] = pd.to_numeric(
        hotels["cheapest_price"], errors="coerce"
    )

    # Examine hotels near each attraction
    for attraction in result.itertuples():
        nearby = hotels[
            hotels.apply(
                lambda h: (
                    pd.notna(h["lat"]) and
                    pd.notna(h["lon"]) and
                    haversine_km(
                        attraction.lat,
                        attraction.lon,
                        h["lat"],
                        h["lon"]
                    ) <= 1.0
                ),
                axis=1
            )
        ]

        nearby_counts.append(len(nearby))

        # Only consider hotels with valid prices
        priced = nearby.dropna(subset=["cheapest_price"])

        if priced.empty:
            cheapest_names.append(None)
            cheapest_prices.append(float("nan"))
        else:
            cheapest = priced.loc[
                priced["cheapest_price"].idxmin()
            ]

            cheapest_names.append(cheapest["name"])
            cheapest_prices.append(cheapest["cheapest_price"])

    result["hotels_1km"] = nearby_counts
    result["cheapest_hotel"] = cheapest_names
    result["cheapest_price"] = cheapest_prices

    return result




def score_attractions(df) -> pd.DataFrame:
    """
    Rank attractions using:
      30% documented significance
      35% nearby hotel availability
      35% historical incident component

    Returns the top 10 attractions.
    """
    result = df.copy()

    if result.empty:
        return result

    # Significance: documented in Wikipedia/Wikidata
    result["significance_score"] = (
        result["has_wikipedia"].fillna(False).astype(float)
    )

    # Hotel availability: normalize by maximum nearby count
    hotel_counts = result["hotels_1km"].fillna(0).clip(lower=0)
    max_hotels = hotel_counts.max()

    result["hotel_score"] = (
        hotel_counts / max_hotels
        if max_hotels > 0 else 0.0
    )

    # Incident component: lower reported counts get higher scores
    incidents = pd.to_numeric(
        result["precinct_avg_incidents"], errors="coerce"
    )

    min_incidents = incidents.min()
    max_incidents = incidents.max()

    if pd.isna(min_incidents) or pd.isna(max_incidents):
        result["incident_score"] = 0.0
    elif max_incidents == min_incidents:
        result["incident_score"] = 1.0
    else:
        result["incident_score"] = (
            (max_incidents - incidents) /
            (max_incidents - min_incidents)
        ).fillna(0.0)

    # Weighted total score
    result["score"] = (
        0.30 * result["significance_score"] +
        0.35 * result["hotel_score"] +
        0.35 * result["incident_score"]
    )

    # Return the top 10, highest score first
    return (
        result.sort_values(
            ["score", "name"],
            ascending=[False, True]
        )
        .head(10)
        .reset_index(drop=True)
    )




def score_precincts(attr, hotels, monthly, month, max_price) -> pd.DataFrame:
    """
    Rank NYC precincts using:
      35% attraction availability
      35% hotels within budget
      30% historical incident component

    Returns the top 5 precincts.
    """

    # Count attractions by precinct
    attraction_counts = (
        attr.groupby("precinct")
        .size()
        .rename("n_attractions")
    )

    # Average reported incidents for the requested month
    selected = monthly[
        (monthly["month"] == month) &
        (monthly["year"].between(2022, 2024))
    ]

    incident_averages = (
        selected.groupby("precinct")["total"]
        .mean()
        .rename("avg_incidents")
    )

    # Prepare hotel data
    hotels = hotels.copy()
    hotels["cheapest_price"] = pd.to_numeric(
        hotels["cheapest_price"], errors="coerce"
    )

    # Count affordable hotels
    affordable = hotels[
        hotels["cheapest_price"] <= max_price
    ]

    hotel_counts = (
        affordable.groupby("precinct")
        .size()
        .rename("hotels_in_budget")
    )

    # Median nightly price for each precinct
    median_prices = (
        affordable.groupby("precinct")["cheapest_price"]
        .median()
        .rename("median_price")
    )

    # Combine all precinct information
    result = pd.concat([
        attraction_counts,
        incident_averages,
        hotel_counts,
        median_prices
    ], axis=1)

    result.index.name = "precinct"
    result = result.reset_index()

    # Only rank precincts with known incident data
    result = result.dropna(subset=["avg_incidents"]).copy()

    # Missing counts become zero
    result["n_attractions"] = (
        result["n_attractions"].fillna(0)
    )
    result["hotels_in_budget"] = (
        result["hotels_in_budget"].fillna(0)
    )

    if result.empty:
        return result

    # Normalize attraction availability
    max_attractions = result["n_attractions"].max()

    result["attraction_score"] = (
        result["n_attractions"] / max_attractions
        if max_attractions > 0 else 0.0
    )

    # Normalize affordable hotel counts
    max_hotels = result["hotels_in_budget"].max()

    result["hotel_score"] = (
        result["hotels_in_budget"] / max_hotels
        if max_hotels > 0 else 0.0
    )

    # Reverse normalization for incident counts
    incidents = result["avg_incidents"]

    min_incidents = incidents.min()
    max_incidents = incidents.max()

    if max_incidents == min_incidents:
        result["incident_score"] = 1.0
    else:
        result["incident_score"] = (
            (max_incidents - incidents) /
            (max_incidents - min_incidents)
        )

    # Final weighted score
    result["score"] = (
        0.35 * result["attraction_score"] +
        0.35 * result["hotel_score"] +
        0.30 * result["incident_score"]
    )

    # Return top 5 precincts
    return (
        result.sort_values(
            ["score", "precinct"],
            ascending=[False, True]
        )
        .head(5)
        .reset_index(drop=True)
    )




def places(month: int, max_price: float):
    """
    Run the Task 8 recommendation pipeline.

    Returns:
        top10: DataFrame of recommended attractions
        top5: DataFrame of recommended precincts
    """

    if not 1 <= month <= 12:
        raise ValueError("month must be between 1 and 12")

    if max_price < 0:
        raise ValueError("max_price cannot be negative")

    # Load the output files from Tasks 1 and 4
    monthly_path = OUT_DIR / "neighbourhood_month.parquet"
    hotels_path = OUT_DIR / "t4_hotels.csv"

    monthly = pd.read_parquet(monthly_path)
    monthly = monthly[~monthly["precinct"].isin(EXCLUDED_PRECINCTS)]
    hotels = pd.read_csv(hotels_path)

    # Fetch attractions from OpenStreetMap (cached)
    attractions = fetch_attractions()

    # Add incident and nearby hotel information
    enriched = attraction_context(
        attractions, hotels, monthly, month
    )

    # Calculate both recommendation rankings
    top10 = score_attractions(enriched)

    top5 = score_precincts(
        attractions, hotels, monthly, month, max_price
    )

    import csv
    from common.config import PRECINCT_NAMES_CSV
    if PRECINCT_NAMES_CSV.exists() and "precinct" in top5.columns:
        with open(PRECINCT_NAMES_CSV, newline="", encoding="utf-8-sig") as f:
            names = {int(r["precinct"]): r["precinct_name"] for r in csv.DictReader(f)}
        top5 = top5.copy()
        top5.insert(1, "precinct_name", [names.get(int(p)) for p in top5["precinct"]])
    return top10, top5



def summarise(top10, top5, month, max_tries=3):
    """LLM summary of the top 10 places and top 5 precincts, number-checked like Task 2.
    Returns (text or None, passed, bad_numbers)."""
    payload = "Top attractions:\n" + top10.round(2).to_csv(index=False) + \
              "\nTop precincts:\n" + top5.round(2).to_csv(index=False)
    user = (f"Month: {MONTHS[month - 1]}\n\n{payload}\n"
            "Write the summary. Copy numbers exactly as they appear in the tables; "
            "do not add, average, round to new values or otherwise compute any number.")
    bad = []
    for attempt in range(max_tries):
        if attempt:
            user += (f"\n\nYour previous answer used numbers that are not in the tables: {bad}. "
                     "Rewrite it using only numbers copied from the tables.")
        text, _ = chat(SYSTEM, user)
        ok, bad = check_numbers(text, payload, allowed={month, 1, 10, 5})
        if ok:
            return text, True, []
        print(f"attempt {attempt + 1} failed number check {bad}:\n{text}\n")
    return None, False, bad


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
        (text or f"_Summary failed the number check ({bad}); showing the tables only._\n\n"
                 f"Top 10 places to visit:\n\n```\n{top10.to_csv(index=False)}```\n\n"
                 f"Top 5 precincts:\n\n```\n{top5.to_csv(index=False)}```") +
        "\n\n_Data: © OpenStreetMap contributors (ODbL); NYPD complaint data; Xotelo prices._\n")
