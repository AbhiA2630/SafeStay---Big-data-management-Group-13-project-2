
import pandas as pd
from unittest.mock import patch

from tasks.t8_places import places

# Simulated OpenStreetMap attractions
attractions = pd.DataFrame([
    {"name": "Attraction A", "lat": 40.758,
     "lon": -73.9855, "precinct": 14,
     "has_wikipedia": True, "kind": "museum"},
    {"name": "Attraction B", "lat": 40.700,
     "lon": -74.0000, "precinct": 1,
     "has_wikipedia": False, "kind": "park"},
])

# Simulated hotel data from Task 4
hotels = pd.DataFrame([
    {"name": "Hotel A", "lat": 40.759,
     "lon": -73.9855, "precinct": 14,
     "cheapest_price": 150},
    {"name": "Hotel B", "lat": 40.701,
     "lon": -74.0000, "precinct": 1,
     "cheapest_price": 120},
])

# Simulated NYPD data from Task 1
monthly = pd.DataFrame([
    {"precinct": 14, "year": 2022, "month": 7, "total": 300},
    {"precinct": 14, "year": 2023, "month": 7, "total": 330},
    {"precinct": 14, "year": 2024, "month": 7, "total": 360},
    {"precinct": 1, "year": 2022, "month": 7, "total": 100},
    {"precinct": 1, "year": 2023, "month": 7, "total": 120},
    {"precinct": 1, "year": 2024, "month": 7, "total": 140},
])

# Replace external data reads with simulated data
with patch("tasks.t8_places.fetch_attractions",
           return_value=attractions), \
     patch("tasks.t8_places.pd.read_csv",
           return_value=hotels), \
     patch("tasks.t8_places.pd.read_parquet",
           return_value=monthly):

    top10, top5 = places(month=7, max_price=200)

print("TOP ATTRACTIONS")
print(top10[["name", "score"]].to_string(index=False))

print("\nTOP PRECINCTS")
print(top5[["precinct", "score"]].to_string(index=False))

assert len(top10) == 2
assert len(top5) == 2

assert set(top10["name"]) == {"Attraction A", "Attraction B"}
assert set(top5["precinct"]) == {1, 14}

assert top10["score"].between(0, 1).all()
assert top5["score"].between(0, 1).all()

print("\nTask 8 integration test passed!")
