from tasks.t5_assistant import extract_request, REQUIRED

reqs = [
    "Cheapest hotel in New York for two nights from 12 March, two adults, under $150 a night.",
    "I'm visiting New York in July. Which areas had the most reported incidents that month?",
    "Book me something nice in New York.",
    "What's the safest hotel in Miami?",
    "When is the best month to visit New York?",
    "Which neighbourhood is best to stay in for museums, under $200 a night?",
    "Hotel in NYC from yesterday for 3 nights under $100",          # past date -> must be rejected
]
for r in reqs:
    fields, intent, errors = extract_request([{"role": "user", "content": r}])
    missing = [f for f in REQUIRED.get(intent, []) if fields.get(f) in (None, "", [])]
    print(f"\n> {r}\n  intent={intent}  missing={missing}  errors={errors}\n  {fields}")