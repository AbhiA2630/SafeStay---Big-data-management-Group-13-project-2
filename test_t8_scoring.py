
import pandas as pd

from tasks.t8_places import score_attractions

# Create three hypothetical attractions
attractions = pd.DataFrame([
    {
        "name": "Attraction A",
        "has_wikipedia": True,
        "hotels_1km": 10,
        "precinct_avg_incidents": 100,
    },
    {
        "name": "Attraction B",
        "has_wikipedia": True,
        "hotels_1km": 5,
        "precinct_avg_incidents": 200,
    },
    {
        "name": "Attraction C",
        "has_wikipedia": False,
        "hotels_1km": 2,
        "precinct_avg_incidents": 300,
    },
])

# Apply our recommendation algorithm
results = score_attractions(attractions)

# Display the results
print(results[[
    "name",
    "significance_score",
    "hotel_score",
    "incident_score",
    "score",
]].to_string(index=False))

# Check the expected ranking
assert results["name"].tolist() == [
    "Attraction A",
    "Attraction B",
    "Attraction C",
]

# Verify the exact scores
assert abs(results.iloc[0]["score"] - 1.00) < 1e-9
assert abs(results.iloc[1]["score"] - 0.65) < 1e-9
assert abs(results.iloc[2]["score"] - 0.07) < 1e-9

# Check that scores stay between 0 and 1
assert results["score"].between(0, 1).all()

print("\nAll attraction scoring tests passed!")



# Create 15 attractions with different hotel counts
many_attractions = pd.DataFrame([
    {
        "name": f"Attraction {i:02d}",
        "has_wikipedia": True,
        "hotels_1km": i,
        "precinct_avg_incidents": 100,
    }
    for i in range(1, 16)
])

top10 = score_attractions(many_attractions)

# Should return exactly 10 attractions
assert len(top10) == 10

# Higher hotel counts should produce higher scores
assert top10.iloc[0]["name"] == "Attraction 15"
assert top10.iloc[-1]["name"] == "Attraction 06"

print("Top-10 selection test passed!")
