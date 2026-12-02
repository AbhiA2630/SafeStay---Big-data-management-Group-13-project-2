
import pandas as pd
from tasks.t8_places import score_precincts

# Sample attractions in three precincts
attractions = pd.DataFrame({
    "precinct": [1, 1, 1, 14, 14, 20]
})

# Sample hotel prices
hotels = pd.DataFrame({
    "precinct": [1, 1, 14, 14, 20],
    "cheapest_price": [100, 150, 180, 250, 120]
})

# Sample July incident data for 2022-2024
monthly = pd.DataFrame({
    "precinct": [1, 1, 1, 14, 14, 14, 20, 20, 20],
    "year": [2022, 2023, 2024] * 3,
    "month": [7] * 9,
    "total": [
        100, 120, 140,    # Precinct 1 -> average 120
        200, 220, 240,    # Precinct 14 -> average 220
        300, 320, 340     # Precinct 20 -> average 320
    ]
})

# User's maximum nightly hotel budget
max_price = 200

results = score_precincts(
    attractions, hotels, monthly, month=7, max_price=max_price
)

print(results[[
    "precinct",
    "n_attractions",
    "avg_incidents",
    "hotels_in_budget",
    "median_price",
    "score"
]].to_string(index=False))

# Verify attraction counts
r = results.set_index("precinct")

assert r.loc[1, "n_attractions"] == 3
assert r.loc[14, "n_attractions"] == 2
assert r.loc[20, "n_attractions"] == 1

# Verify historical monthly averages
assert r.loc[1, "avg_incidents"] == 120
assert r.loc[14, "avg_incidents"] == 220
assert r.loc[20, "avg_incidents"] == 320

# Verify affordable hotel counts
assert r.loc[1, "hotels_in_budget"] == 2
assert r.loc[14, "hotels_in_budget"] == 1
assert r.loc[20, "hotels_in_budget"] == 1

# Verify final ranking
assert results["precinct"].tolist() == [1, 14, 20]

# Verify scores are normalized
assert results["score"].between(0, 1).all()

print("\nAll precinct scoring tests passed!")
