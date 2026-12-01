"""Task 5: natural-language assistant logic (no UI here; app.py calls this). Owners: C (parsing), D (wiring).

    state = new_state()
    reply, state, sources = handle_message("Cheapest hotel in NYC ...", state)
"""
import json
import pandas as pd
from datetime import date
import math
import calendar

from common.llm import chat, chat_json
from common.numcheck import check_numbers

FIELDS = ["city", "check_in", "nights", "guests", "max_price_per_night", "month", "preferences"]

EXTRACT_SYSTEM = f"""Extract a travel request into JSON with exactly these keys: {FIELDS}.
- city: the city named, as written. check_in: YYYY-MM-DD (today is {{today}}; resolve relative dates; if the user gives a day and month without a year, use the next such date after today).
- nights, guests: integers. max_price_per_night: number in USD. month: 1-12.
- preferences: short list of strings (e.g. "museums", "quiet").
- Use null for anything the user did not say. Never guess.
- Also return "intent": one of hotel_search, outlook, best_month, places, nearby, other.
  Use "nearby" when the user wants other hotels near a specific hotel.
- Also return "hotel": the name of a specific hotel the user names, as written, else null.
Combine information from the whole conversation. Return ONLY JSON."""

ANSWER_SYSTEM = """You are SafeStay, a New York trip assistant. Answer using ONLY the data provided.
Every number you write must appear in the data. Say "reported incidents", never "dangerous" or "safe".
Mention when hotel prices were retrieved. Be concise. Only mention reported incidents if incident figures are in the data. If they are not, say nothing about incidents.
Never treat missing data as zero."""

# which fields each intent needs before we can answer (TODO(C): agree with the team)
REQUIRED = {
    "hotel_search": ["check_in", "nights", "guests", "max_price_per_night"],
    "nearby": ["hotel"],     # alternatives come from the saved Task 4 search
    "outlook": ["month"],
    "places": ["month"],
    "best_month": [],
}


def new_state():
    # "hotel" is extra (not one of the 7 required JSON fields); used for nearby searches
    return {"history": [], "fields": {**{k: None for k in FIELDS}, "hotel": None}}


def extract_request(history):
    """C: LLM -> JSON; then validate in code.
    Returns (fields, intent, errors).
    """

    convo = "\n".join(
        f"{m['role']}: {m['content']}" for m in history
    )

    try:
        obj, _, _ = chat_json(
            EXTRACT_SYSTEM.replace("{today}", date.today().isoformat()),
            convo
        )
    except ValueError as e:          # no JSON / unparseable JSON in the reply
        return {k: None for k in FIELDS}, "other", [f"Could not read the model's JSON: {e}"]

    errors = []

    # Validate JSON structure
    if not isinstance(obj, dict):
        return {k: None for k in FIELDS}, "other", [
            "Invalid JSON structure"
        ]

    fields = {k: obj.get(k) for k in FIELDS}
    hotel = obj.get("hotel")
    fields["hotel"] = hotel.strip() if isinstance(hotel, str) and hotel.strip() else None
    intent = obj.get("intent", "other")

    # Validate intent
    if not isinstance(intent, str) or intent not in REQUIRED:
        intent = "other"

    # Validate city
    city = fields["city"]

    if city is not None:
        if not isinstance(city, str) or not city.strip():
            errors.append("City must be a nonempty string")
            fields["city"] = None

    # Validate nights and guests
    for key in ("nights", "guests"):
        value = fields[key]

        if value is not None:
            if type(value) is not int or value < 1:
                errors.append(f"{key} must be a positive integer")
                fields[key] = None

    # Validate month
    month = fields["month"]

    if month is not None:
        if type(month) is not int or not 1 <= month <= 12:
            errors.append("Month must be an integer between 1 and 12")
            fields["month"] = None

    # Validate check-in date
    check_in = fields["check_in"]

    if check_in is not None:
        try:
            parsed = date.fromisoformat(check_in)
            today = date.today()

            # Calculate the date exactly 11 months from today
            target = today.month - 1 + 11
            year = today.year + target // 12
            month = target % 12 + 1

            day = min(
                today.day,
                calendar.monthrange(year, month)[1]
            )

            latest = date(year, month, day)

            if parsed.isoformat() != check_in:
                raise ValueError("Invalid date format")

            if not today < parsed < latest:
                raise ValueError("Date outside booking window")

        except (ValueError, TypeError):
            errors.append(
                "Check-in must be YYYY-MM-DD and less than "
                "11 months in the future"
            )
            fields["check_in"] = None

    # Validate nightly budget
    price = fields["max_price_per_night"]

    if price is not None:
        if (
            type(price) not in (int, float)
            or not math.isfinite(price)
            or price <= 0
        ):
            errors.append("Nightly budget must be a positive number")
            fields["max_price_per_night"] = None

    # Validate preferences
    preferences = fields["preferences"]

    if preferences is not None:
        if (
            not isinstance(preferences, list)
            or not all(isinstance(p, str) for p in preferences)
        ):
            errors.append("Preferences must be a list of strings")
            fields["preferences"] = []

    return fields, intent, errors

def is_new_york(city):
    return city is None or city.strip().lower() in {
        "new york", "new york city", "new york, ny", "ny", "nyc",
        "manhattan", "brooklyn", "queens", "the bronx", "bronx", "staten island"}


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
    reply = write_answer(message, facts, state["fields"])        # C                        # C
    state["history"].append({"role": "assistant", "content": reply})
    return reply, state, sources


def follow_up_question(missing):
    labels = {"check_in": "your check-in date", "nights": "how many nights",
              "max_price_per_night": "your nightly budget", "month": "which month", "guests": "how many guests",
              "hotel": "which hotel you want alternatives near"}
    return "Could you tell me " + ", ".join(labels[m] for m in missing) + "?"



def run_tasks(intent, fields):
    """
    Route a user request to the appropriate project task.

    Returns:
        facts: dictionary containing factual results
        sources: list of data sources used
    """

    # Task 8: Attraction and precinct recommendations
    if intent == "places":
        from tasks.t8_places import places

        month = int(fields["month"])

        # Default hotel budget when none is provided
        max_price = float(
            fields.get("max_price_per_night") or 200
        )

        # Run our Task 8 recommendation pipeline
        top10, top5 = places(month, max_price)

        # Convert DataFrames to structured dictionaries
        facts = {
            "month": month,
            "max_price_per_night": max_price,
            "attractions": top10.round(2).to_dict(
                orient="records"
            ),
            "precincts": top5.round(2).to_dict(
                orient="records"
            )
        }

        # Describe where the information originated
        sources = [
            {
                "name": "OpenStreetMap attractions",
                "kind": "data"
            },
            {
                "name": "NYPD reported incidents (2022-2024)",
                "kind": "data"
            },
            {
                "name": "Xotelo hotel pricing",
                "kind": "api"
            }
        ]

        return facts, sources

    # Other intents will be implemented next

    # Task 6: Best months to visit NYC
    if intent == "best_month":
        from tasks.t6_best_months import best_months

        # Run Task 6's ranking algorithm
        rankings = best_months()

        # Convert results to structured facts
        facts = {
            "ranking_method": (
                "60% temperature deviation from 70 F, "
                "40% historical reported incidents; "
                "lower score is better"
            ),
            "months": rankings.round(2).to_dict(
                orient="records"
            )
        }

        sources = [
            {
                "name": "Historical NYC temperature data",
                "kind": "data"
            },
            {
                "name": "NYPD reported incidents (2022-2024)",
                "kind": "data"
            }
        ]

        return facts, sources
    
    
    # Task 2: Monthly NYPD precinct outlook
    if intent == "outlook":
        from tasks.t2_outlook import outlook
        from common.config import MONTHS

        month = int(fields["month"])

        # Retrieve Task 2's precinct analysis
        outlook_results = outlook(month)

        facts = {
            "month": MONTHS[month - 1],
            "data_period": "2022-2024",
            "description": (
                "Historical monthly averages of reported "
                "NYPD incidents by precinct"
            ),
            "precincts": outlook_results.round(2).to_dict(
                orient="records"
            )
        }

        sources = [
            {
                "name": "NYPD Complaint Data (NYC Open Data)",
                "kind": "data"
            }
        ]

        return facts, sources



    # Task 4: Search hotels by date and budget
    if intent == "hotel_search":
        from tasks.t4_hotels import search_hotels

        # Extract the user's travel details
        check_in = date.fromisoformat(fields["check_in"])
        nights = int(fields["nights"])
        guests = int(fields.get("guests") or 2)
        max_price = float(fields["max_price_per_night"])

        # Call Task 4's hotel search
        hotels, metadata = search_hotels(
            check_in=check_in,
            nights=nights,
            guests=guests,
            max_price=max_price,
            limit=60,          # same hotel list as outputs/t4_hotels.csv
            live=False
        )

        # Filter hotels to the requested nightly budget
        hotels = hotels.copy()

        if not hotels.empty:
            hotels["cheapest_price"] = (
                pd.to_numeric(
                    hotels["cheapest_price"],
                    errors="coerce"
                )
            )

            hotels = hotels[
                hotels["cheapest_price"] <= max_price
            ].sort_values("cheapest_price")

        facts = {
            "check_in": check_in.isoformat(),
            "nights": nights,
            "guests": guests,
            "max_price_per_night": max_price,
            "hotels": hotels.head(10).round(2).to_dict(
                orient="records"
            ),
            "price_source": metadata.get("source"),
            "price_age_hours": metadata.get("age_hours"),
            "warning": metadata.get("warning")
        }

        sources = [
            {
                "name": "Xotelo hotel prices",
                "kind": "api",
                "retrieved_at": metadata.get("retrieved_at"),
                "age_hours": metadata.get("age_hours"),
                "cache_status": metadata.get("source")
            }
        ]

        return facts, sources

    # Task 4: Find nearby alternative hotels
    if intent == "nearby":
        from tasks.t4_nearby import nearby
        from common.config import OUT_DIR

        # Load hotels previously retrieved by Task 4
        hotels_path = OUT_DIR / "t4_hotels.csv"

        if not hotels_path.exists():
            return {
                "message": "Hotel data is not available yet."
            }, []

        hotels = pd.read_csv(hotels_path)

        # Identify the hotel the user named (part of its name is enough) or its key
        from tasks.t4_nearby import find_hotel
        wanted = fields.get("hotel") or fields.get("hotel_key")
        if not wanted:
            return {"message": "Please name a hotel to find nearby alternatives."}, []
        try:
            me = find_hotel(hotels, str(wanted))
        except (KeyError, ValueError) as e:
            return {
                "message": f"Could not pick one hotel matching {wanted!r}: {e}",
                "some_hotels_in_our_search": hotels["name"].head(10).tolist(),
            }, []
        hotel_key = me["hotel_key"]

        # Find alternative hotels within 2 km
        alternatives = nearby(
            hotels,
            hotel_key,
            km=2.0
        )

        facts = {
            "selected_hotel": me["name"],
            "selected_hotel_key": hotel_key,
            "radius_km": 2.0,
            "alternatives": alternatives.round(2).to_dict(
                orient="records"
            )
        }

        sources = [
            {
                "name": "Xotelo hotel pricing and locations",
                "kind": "data"
            }
        ]

        return facts, sources

    raise NotImplementedError(
        f"Task routing not implemented for intent: {intent}"
    )




def write_answer(question, facts, fields, max_tries=2):
    payload = json.dumps({"requests": fields, "results": facts}, default=str)

    user = f"Question: {question}\n\nData:\n{payload}"
    bad = []
    for attempt in range(max_tries):
        if attempt:
            user += f"\n\nYour previous answer used numbers not in the data: {bad}. Use only numbers from the data."
        text, _ = chat(ANSWER_SYSTEM, user)
        ok, bad = check_numbers(text, payload)
        if ok:
            return text
    # Number check failed every time: show the facts themselves instead of an unchecked answer
    return ("I couldn't write a summary that passed our number check, so here are the results "
            "straight from our data:\n\n```json\n" + json.dumps(facts, indent=2, default=str) + "\n```")

