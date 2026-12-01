from common.numcheck import check_numbers

rows = [
    {"precinct": 14, "precinct_name": "Midtown South", "avg_month": 812.33,
     "share_pct": 6.14, "seasonal_ratio": 1.18, "price": 1234, "weekly_price": 1200},
]

cases = [
    # (text the LLM might write, extra allowed numbers, what YOU expect: True/False)
    ("Precinct 14 averaged 812 reported incidents.",          set(), True),
    ("Precinct 14 averaged 813 reported incidents.",          set(), False),
    ("That is 6.1% of the city total.",                       set(), True),
    ("Incidents rise 1.2x in this month.",                    set(), True),
    ("A room costs $1,234 per night.",                        set(), True),
    ("Over 2022-2024, Precinct 14 averaged 812.",             set(), False),
    ("Over 2022-2024, Precinct 14 averaged 812.",             {2022, 2024}, True),
    ("About 3.4k reported incidents a year.",                 set(), False),
    ("Hotels within 2 km.",              {2},  True),
    ("Hotels within 2km.",               {2},  True),   # no space: the trickier one
    ("Prices start at $1.2k a week.",    set(), True),   # needs "weekly_price": 1200 in rows
]

for text, allowed, expected in cases:
    ok, bad = check_numbers(text, rows, allowed=allowed)
    flag = "" if ok == expected else "   <-- SURPRISE"
    print(f"{ok!s:5} bad={bad}  | {text}{flag}")

def test_csv_adjacent_integers_are_separate_values():
    csv = "precinct,n_attractions,avg_incidents\n10,114,320.0\n1,103,720.33\n"
    ok, bad = check_numbers("Precinct 10 has 114 attractions and 320 incidents; Precinct 1 720.33.", csv)
    assert ok, bad
    assert not check_numbers("Precinct 10 has 999 attractions.", csv)[0]
