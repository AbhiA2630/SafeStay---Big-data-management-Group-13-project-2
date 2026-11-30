import pandas as pd
from tasks.t2_outlook import summarise

rows = pd.DataFrame([
    # precinct, name, list, avg_month, share_pct, seasonal_ratio, persons, property
    (14, "Midtown South", "most",    812.33, 6.14, 1.18, 210.0, 455.67),
    (75, "East New York", "most",    790.00, 5.97, 1.05, 260.33, 330.0),
    (40, "Mott Haven",    "rising",  540.67, 4.08, 1.31, 190.0, 210.33),
    (22, "Central Park",  "fewest",   18.33, 0.14, 1.40,   4.0,  11.67),
    (100,"Rockaway",      "fewest",   95.00, 0.72, 1.36,  30.0,  40.33),
], columns=["precinct","precinct_name","list","avg_month","share_pct",
            "seasonal_ratio","persons","property"])

text, ok, bad = summarise(rows, month=7)
print("PASSED:", ok, "| bad numbers:", bad)
print(text)