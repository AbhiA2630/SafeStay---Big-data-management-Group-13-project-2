
from unittest.mock import patch

from tasks.t8_places import fetch_attractions

# Simulated OpenStreetMap API response
sample_data = {
    "elements": [
        {
            "lat": 40.78, "lon": -73.97,
            "tags": {
                "name": "Major Park",
                "leisure": "park",
                "wikipedia": "en:Major Park"
            }
        },
        {
            "lat": 40.77, "lon": -73.96,
            "tags": {
                "name": "Small Park",
                "leisure": "park"
            }
        },
        {
            "lat": 40.76, "lon": -73.98,
            "tags": {
                "name": "Museum A",
                "tourism": "museum"
            }
        }
    ]
}

with patch("tasks.t8_places.cached_post",
           return_value=(sample_data, {})), \
     patch("tasks.t8_places.precinct_of",
           return_value=14):

    result = fetch_attractions()

print(result[["name", "kind", "has_wikipedia"]].to_string(index=False))

names = result["name"].tolist()

assert "Major Park" in names
assert "Small Park" not in names
assert "Museum A" in names
assert len(result) == 2

print("\nAttraction filtering test passed!")
