"""Task 5: natural-language assistant logic (no UI here; app.py calls this). Owners: C (parsing), D (wiring).

    state = new_state()
    reply, state, sources = handle_message("Cheapest hotel in NYC ...", state)
"""
import json
from datetime import date

from common.llm import chat, chat_json
from common.numcheck import check_numbers

FIELDS = ["city", "check_in", "nights", "guests", "max_price_per_night", "month", "preferences"]

EXTRACT_SYSTEM = f"""Extract a travel request into JSON with exactly these keys: {FIELDS}.
- city: the city named, as written. check_in: YYYY-MM-DD (today is {{today}}; resolve relative dates).
- nights, guests: integers. max_price_per_night: number in USD. month: 1-12.
- preferences: short list of strings (e.g. "museums", "quiet").
- Use null for anything the user did not say. Never guess.
- Also return "intent": one of hotel_search, outlook, best_month, places, nearby, other.
Combine information from the whole conversation. Return ONLY JSON."""

ANSWER_SYSTEM = """You are SafeStay, a New York trip assistant. Answer using ONLY the data provided.
Every number you write must appear in the data. Say "reported incidents", never "dangerous" or "safe".
Mention when hotel prices were retrieved. Be concise."""

# which fields each intent needs before we can answer (TODO(C): agree with the team)
REQUIRED = {
    "hotel_search": ["check_in", "nights", "max_price_per_night"],
    "nearby": ["check_in", "nights"],
    "outlook": ["month"],
    "places": ["month"],
    "best_month": [],
}


def new_state():
    return {"history": [], "fields": {k: None for k in FIELDS}}


def extract_request(history):
    """C: LLM -> JSON; then validate in code. Returns (fields, intent, errors)."""
    convo = "\n".join(f"{m['role']}: {m['content']}" for m in history)
    obj, _, _ = chat_json(EXTRACT_SYSTEM.replace("{today}", date.today().isoformat()), convo)
    errors = []
    # TODO(C): type checks: ints, month 1-12, check_in parses and is in the future (< 11 months), price > 0
    return {k: obj.get(k) for k in FIELDS}, obj.get("intent", "other"), errors


def is_new_york(city):
    return city is None or city.strip().lower() in {"new york", "new york city", "nyc", "manhattan", "brooklyn"}


def handle_message(message, state):
    """Returns (reply_text, state, sources) where sources = list of dicts for the UI
    (name, kind: data/api, retrieved_at or 'cached Xh ago')."""
    state["history"].append({"role": "user", "content": message})
    fields, intent, errors = extract_request(state["history"])
    state["fields"].update({k: v for k, v in fields.items() if v is not None})

    if not is_new_york(state["fields"]["city"]):
        reply = f"Sorry, SafeStay only covers New York, so I can't help with {state['fields']['city']}."
        state["history"].append({"role": "assistant", "content": reply})
        return reply, state, []
    if intent == "other":
        reply = "I can help with New York hotels, reported incidents by month, the best month to visit, and places to visit."
        state["history"].append({"role": "assistant", "content": reply})
        return reply, state, []

    missing = [f for f in REQUIRED.get(intent, []) if state["fields"].get(f) in (None, "", [])]
    if missing:
        reply = follow_up_question(missing)
        state["history"].append({"role": "assistant", "content": reply})
        return reply, state, []

    facts, sources = run_tasks(intent, state["fields"])          # D
    reply = write_answer(message, facts)                         # C
    state["history"].append({"role": "assistant", "content": reply})
    return reply, state, sources


def follow_up_question(missing):
    labels = {"check_in": "your check-in date", "nights": "how many nights",
              "max_price_per_night": "your nightly budget", "month": "which month", "guests": "how many guests"}
    return "Could you tell me " + ", ".join(labels[m] for m in missing) + "?"


def run_tasks(intent, fields):
    """D: call outlook / search_hotels / nearby / best_months / places; return (facts_dict, sources)."""
    raise NotImplementedError


def write_answer(question, facts, max_tries=2):
    payload = json.dumps(facts, default=str)
    for _ in range(max_tries):
        text, _ = chat(ANSWER_SYSTEM, f"Question: {question}\n\nData:\n{payload}")
        ok, bad = check_numbers(text, payload, allowed=set())
        if ok:
            return text
    return "I couldn't write a summary that matched the data exactly, so here are the results tables."
