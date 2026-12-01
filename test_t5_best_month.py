
import pandas as pd
from unittest.mock import patch

from tasks.t5_assistant import run_tasks

# Simulated results from Task 6
sample_months = pd.DataFrame([
    {
        "month": 5,
        "month_name": "May",
        "avg_temp_f": 68.5,
        "avg_incidents": 4000,
        "score": 0.15,
        "rank": 1
    },
    {
        "month": 9,
        "month_name": "September",
        "avg_temp_f": 71.2,
        "avg_incidents": 4300,
        "score": 0.22,
        "rank": 2
    }
])

with patch(
    "tasks.t6_best_months.best_months",
    return_value=sample_months
) as mock_best_months:

    facts, sources = run_tasks("best_month", {})

    # Verify correct task was called
    mock_best_months.assert_called_once_with()

assert len(facts["months"]) == 2
assert facts["months"][0]["month_name"] == "May"
assert facts["months"][0]["rank"] == 1
assert facts["months"][1]["month_name"] == "September"

assert len(sources) == 2
assert "temperature" in sources[0]["name"].lower()

print("MONTH RANKINGS:")
for month in facts["months"]:
    print(
        month["rank"],
        month["month_name"],
        month["score"]
    )

print("\nTask 5 best-month routing test passed!")
