from tasks.t3_llm_compare import validate

real = {1, 14, 22, 75}
messy = {"precincts": [
    {"precinct": 14, "rating": 5, "est_incidents_per_month": 800},
    {"precinct": "Precinct 22", "rating": "1", "est_incidents_per_month": 20},
    {"precinct": 75, "rating": 6, "est_incidents_per_month": 700},     # bad rating
    {"precinct": 14, "rating": 4, "est_incidents_per_month": 750},     # duplicate
    {"precinct": 999, "rating": 3, "est_incidents_per_month": 100},    # invented
    {"precinct": "abc", "rating": 2, "est_incidents_per_month": 50},   # unparseable
    "not a dict",
]}

clean, skipped, invented, errors = validate(messy, real)
print("clean:   ", clean)
print("skipped: ", sorted(skipped))
print("invented:", sorted(invented))
print("errors:")
for e in errors: print("  -", e)