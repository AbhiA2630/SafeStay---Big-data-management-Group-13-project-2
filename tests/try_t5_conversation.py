import tasks.t5_assistant as a

def fake_run_tasks(intent, fields):
    facts = {"intent": intent,
             "hotels": [{"name": "Pod Times Square", "precinct": 14, "cheapest_price": 139.0,
                         "cheapest_site": "Booking.com", "nights": fields["nights"],
                         "total": 139.0 * fields["nights"], "retrieved_at": "2026-11-30T20:00:00Z"}]}
    return facts, ["Xotelo prices retrieved 2026-11-30 20:00 UTC (fake test data)"]

a.run_tasks = fake_run_tasks          # stand-in until D writes the real one

state = a.new_state()
for msg in ["Book me something nice in New York.",
            "From January 15 for 3 nights, 2 of us, under $200 a night."]:
    reply, state, sources = a.handle_message(msg, state)
    print(f"\nUSER: {msg}\nBOT:  {reply}\nSOURCES: {sources}\nFIELDS: {state['fields']}")