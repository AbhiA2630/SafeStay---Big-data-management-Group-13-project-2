
import pandas as pd
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.t5_assistant import run_tasks

hotels = pd.DataFrame([
    {
        "hotel_key": "H001",
        "name": "Hotel A",
        "lat": 40.758,
        "lon": -73.985,
        "cheapest_price": 150
    },
    {
        "hotel_key": "H002",
        "name": "Hotel B",
        "lat": 40.759,
        "lon": -73.984,
        "cheapest_price": 120
    }
])

alternatives = pd.DataFrame([
    {
        "chosen_hotel": "Hotel A",
        "name": "Hotel B",
        "cheapest_price": 120,
        "distance_km": 0.14
    }
])

with TemporaryDirectory() as temp:
    path = Path(temp) / "t4_hotels.csv"
    hotels.to_csv(path, index=False)

    # Replace the output directory with our test directory
    with patch("common.config.OUT_DIR", Path(temp)), \
         patch(
             "tasks.t4_nearby.nearby",
             return_value=alternatives
         ) as mock_nearby:

        # The function imports OUT_DIR locally
        facts, sources = run_tasks(
            "nearby",
            {"hotel_key": "H001"}
        )

        mock_nearby.assert_called_once()

assert facts["selected_hotel_key"] == "H001"
assert facts["radius_km"] == 2.0
assert len(facts["alternatives"]) == 1
assert facts["alternatives"][0]["name"] == "Hotel B"

print("Task 5 nearby routing test passed!")
