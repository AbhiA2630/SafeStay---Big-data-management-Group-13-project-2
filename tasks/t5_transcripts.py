from tasks.t5_assistant import new_state, handle_message
from common.config import OUT_DIR

CONVERSATIONS = {
    "1. Complete hotel search": ["Cheapest hotel in New York for two nights from 12 March, two adults, under $150 a night."],
    "2. Missing fields, then answered": ["Book me something nice in New York.",
                                         "From January 15 for 3 nights, 2 of us, under $200 a night."],
    "3. Out of scope (another city)": ["What's the safest hotel in Miami?"],
        "4. Monthly outlook": [
        "Which New York precincts have the fewest reported incidents in July?"
    ],
    "5. Best month": [
        "What is the best month to visit New York based on weather and reported incidents?"
    ],
    "6. Places with missing month, then answered": [
        "What museums and attractions should I visit in New York?",
        "December."
    ],
}

def fmt(s):
    return s if isinstance(s, str) else ", ".join(f"{k}: {v}" for k, v in s.items() if v)


lines = ["# Task 5 transcripts\n"]
for title, msgs in CONVERSATIONS.items():
    state = new_state()
    lines.append(f"\n## {title}\n")
    for m in msgs:
        reply, state, sources = handle_message(m, state)
        lines.append(f"**User:** {m}\n\n**SafeStay:** {reply}\n")
        for s in sources:
            lines.append(f"> Source: {fmt(s)}\n")
        lines.append(f"_Behaviour: {state['last']['behaviour']}_\n")
(OUT_DIR / "t5_transcripts.md").write_text("\n".join(lines))