
import pandas as pd
from unittest.mock import patch

from tasks.t5_assistant import run_tasks

# Simulated Task 2 outlook results
sample_outlook = pd.DataFrame([
    {
        "precinct": 14,
        "precinct_name": "Midtown South",
        "list": "most",
        "avg_month": 420.0,
        "share_pct": 3.5,
        "seasonal_ratio": 1.12,
        "persons": 100.0,
        "property": 250.0
    },
    {
        "precinct": 1,
        "precinct_name": "Lower Manhattan",
        "list": "fewest",
        "avg_month": 120.0,
        "share_pct": 1.0,
        "seasonal_ratio": 0.92,
        "persons": 30.0,
        "property": 70.0
    }
])

fields = {
    "city": "NYC",
    "month": 7
}

with patch(
    "tasks.t2_outlook.outlook",
    return_value=sample_outlook
) as mock_outlook:

    facts, sources = run_tasks("outlook", fields)
    mock_outlook.assert_called_once_with(7)

assert facts["month"] == "July"
assert facts["data_period"] == "2022-2024"
assert len(facts["precincts"]) == 2
assert facts["precincts"][0]["precinct"] == 14
assert facts["precincts"][1]["avg_month"] == 120.0

assert len(sources) == 1
assert sources[0]["kind"] == "data"

print("MONTH:", facts["month"])
print("PRECINCTS:", len(facts["precincts"]))
print("SOURCES:", sources)

print("\nTask 5 outlook routing test passed!")
