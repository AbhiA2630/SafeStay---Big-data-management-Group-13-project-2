
import pandas as pd

from tasks.t8_places import attraction_context

# Two sample attractions
attractions = pd.DataFrame([
    {
        "name": "Attraction A",
        "lat": 40.7580,
        "lon": -73.9855,
        "precinct": 14,
        "kind": "museum",
        "has_wikipedia": True,
    },
    {
        "name": "Attraction B",
        "lat": 40.7000,
        "lon": -74.0000,
        "precinct": 1,
        "kind": "park",
        "has_wikipedia": False,
    },
])

# Three sample hotels
hotels = pd.DataFrame([
    {
        "name": "Hotel A",
        "lat": 40.7590,
        "lon": -73.9855,
        "cheapest_price": 150,
    },
    {
        "name": "Hotel B",
        "lat": 40.7600,
        "lon": -73.9855,
        "cheapest_price": 120,
    },
    {
        "name": "Hotel C",
        "lat": 40.7200,
        "lon": -74.0000,
        "cheapest_price": 90,
    },
])

# Sample monthly NYPD statistics
monthly = pd.DataFrame([
    {"precinct": 14, "year": 2022, "month": 7, "total": 300},
    {"precinct": 14, "year": 2023, "month": 7, "total": 330},
    {"precinct": 14, "year": 2024, "month": 7, "total": 360},
    {"precinct": 1, "year": 2022, "month": 7, "total": 100},
    {"precinct": 1, "year": 2023, "month": 7, "total": 120},
    {"precinct": 1, "year": 2024, "month": 7, "total": 140},
])

result = attraction_context(
    attractions,
    hotels,
    monthly,
    month=7
)

print(result[[
    "name",
    "precinct_avg_incidents",
    "hotels_1km",
    "cheapest_hotel",
    "cheapest_price",
]].to_string(index=False))

# Verify the calculations
a = result.set_index("name")

assert a.loc["Attraction A", "precinct_avg_incidents"] == 330
assert a.loc["Attraction A", "hotels_1km"] == 2
assert a.loc["Attraction A", "cheapest_hotel"] == "Hotel B"
assert a.loc["Attraction A", "cheapest_price"] == 120

assert a.loc["Attraction B", "precinct_avg_incidents"] == 120
assert a.loc["Attraction B", "hotels_1km"] == 0
assert pd.isna(a.loc["Attraction B", "cheapest_price"])

print("\nAll Task 8 context tests passed!")
