
import pandas as pd
from unittest.mock import patch

from tasks.t5_assistant import run_tasks

# Simulated results from Task 8
top10 = pd.DataFrame([
    {"name": "Attraction A", "score": 0.92, "precinct": 14},
    {"name": "Attraction B", "score": 0.85, "precinct": 1},
])

top5 = pd.DataFrame([
    {"precinct": 14, "score": 0.88, "n_attractions": 12},
    {"precinct": 1, "score": 0.75, "n_attractions": 8},
])

# Simulate a request extracted by the assistant
fields = {
    "city": "NYC",
    "month": 7,
    "max_price_per_night": 200,
}

# Replace the real Task 8 call with sample results
with patch("tasks.t8_places.places", return_value=(top10, top5)) as mock_places:
    facts, sources = run_tasks("places", fields)

    # Verify Task 8 received the correct arguments
    mock_places.assert_called_once_with(7, 200.0)

# Check that the facts contain the expected information
assert facts["month"] == 7
assert facts["max_price_per_night"] == 200
assert len(facts["attractions"]) == 2
assert len(facts["precincts"]) == 2

assert facts["attractions"][0]["name"] == "Attraction A"
assert facts["attractions"][0]["score"] == 0.92
assert facts["precincts"][0]["precinct"] == 14

# Check source information
assert len(sources) == 3
assert sources[0]["name"] == "OpenStreetMap attractions"

print("FACTS RETURNED:")
print(facts)

print("\nSOURCES RETURNED:")
print(sources)

print("\nTask 5 places routing test passed!")
