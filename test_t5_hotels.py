
import pandas as pd
from datetime import date
from unittest.mock import patch

from tasks.t5_assistant import run_tasks

sample_hotels = pd.DataFrame([
    {
        "name": "Hotel A",
        "cheapest_price": 180,
        "retrieved_at": "2026-11-28"
    },
    {
        "name": "Hotel B",
        "cheapest_price": 120,
        "retrieved_at": "2026-11-28"
    },
    {
        "name": "Hotel C",
        "cheapest_price": 145,
        "retrieved_at": "2026-11-28"
    }
])

metadata = {
    "source": "cached",
    "age_hours": 3.5,
    "warning": None
}

fields = {
    "check_in": "2027-03-12",
    "nights": 2,
    "guests": 2,
    "max_price_per_night": 150
}

with patch(
    "tasks.t4_hotels.search_hotels",
    return_value=(sample_hotels, metadata)
) as mock_search:

    facts, sources = run_tasks("hotel_search", fields)

    mock_search.assert_called_once_with(
        check_in=date(2027, 3, 12),
        nights=2,
        guests=2,
        max_price=150.0,
        limit=60,
        live=False
    )

# Hotel A should be excluded because it costs $180
names = [h["name"] for h in facts["hotels"]]

assert names == ["Hotel B", "Hotel C"]
assert facts["hotels"][0]["cheapest_price"] == 120
assert facts["max_price_per_night"] == 150
assert facts["price_source"] == "cached"
assert sources[0]["cache_status"] == "cached"

print("HOTELS WITHIN BUDGET:")
for hotel in facts["hotels"]:
    print(hotel["name"], "$" + str(hotel["cheapest_price"]))

print("\nTask 5 hotel search test passed!")
