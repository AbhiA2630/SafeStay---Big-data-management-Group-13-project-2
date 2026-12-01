"""Task 7: evaluate the assistant on >= 20 hand-labelled requests. Owner: C (Abhinav).

1. Write tests/eval_requests.json BY HAND before running anything:
   each case = id, request, expected_fields (all 7 fields), expected_behaviour (answer / follow_up / decline).
   Relative dates ("next weekend") are labelled for the run date printed in the summary.
2. python -m tasks.t7_eval
   -> outputs/t7_evaluation.csv   one row per request
   -> outputs/t7_summary.md       results table for the report

Measures (assignment Task 7):
  - how often extracted fields match the hand labels (overall and per field)
  - how often answers pass the number check
  - how often the assistant correctly asks a follow-up or declines
  - time and number of API calls per request
"""
import sys
import json
import statistics
import time
from datetime import date
from urllib.parse import urlparse

import pandas as pd
import requests

from common import llm
from common import cache
from common.config import ROOT, OUT_DIR
from tasks.t5_assistant import new_state, handle_message, FIELDS

BEHAVIOURS = {"answer", "follow_up", "decline"}
NYC_ALIASES = {"new york", "new york city", "nyc", "manhattan", "brooklyn"}
SCORED = [f for f in FIELDS if f != "preferences"]


# ---------- count real HTTP calls (cache hits never reach requests.request) ----------
LIVE_CALLS = []                      # host of every live HTTP request made during one case
_real_request = requests.request


def _counting_request(method, url, *args, **kwargs):
    LIVE_CALLS.append(urlparse(url).netloc)
    return _real_request(method, url, *args, **kwargs)


requests.request = _counting_request   # common/cache.py calls requests.request for every live call


# ---------- label checks and field comparison ----------
def check_labels(cases):
    """Fail early if the hand-labelled file is malformed (better than a silent wrong score)."""
    ids = set()
    for c in cases:
        assert c["id"] not in ids, f"duplicate id {c['id']}"
        ids.add(c["id"])
        missing = set(FIELDS) - set(c["expected_fields"])
        assert not missing, f"case {c['id']}: expected_fields missing {missing}"
        assert c["expected_behaviour"] in BEHAVIOURS, f"case {c['id']}: bad behaviour {c['expected_behaviour']}"
    if len(cases) < 20:
        print(f"WARNING: only {len(cases)} cases; the assignment needs at least 20.")


def norm(field, value):
    """Make equivalent values compare equal: None/''/[] are 'empty', 150 == 150.0,
    'NYC' == 'New York', preferences compared as a lowercase set."""
    if value in (None, "", []):
        return None
    if field == "city":
        v = str(value).strip().lower()
        return "new york" if v in NYC_ALIASES else v
    if field in ("nights", "guests", "month", "max_price_per_night"):
        try:
            return float(value)
        except (TypeError, ValueError):
            return str(value)
    if field == "preferences":
        items = value if isinstance(value, list) else [value]
        return tuple(sorted(str(p).strip().lower() for p in items))
    return str(value).strip()


def compare(expected, actual):
    """-> (number correct, list of wrong field names)"""
    wrong = [f for f in FIELDS if norm(f, expected.get(f)) != norm(f, actual.get(f))]
    return len(FIELDS) - len(wrong), wrong


# ---------- run ----------
def run_case(c):
    LIVE_CALLS.clear()
    llm.CALL_LOG.clear()
    t0 = time.time()
    error = None
    try:
        reply, state, _ = handle_message(c["request"], new_state())
        actual = state["fields"]
        last = state.get("last", {})
    except Exception as e:                     # one broken case must not stop the evaluation
        reply, actual, last, error = "", {}, {}, f"{type(e).__name__}: {e}"
    elapsed = time.time() - t0

    correct, wrong = compare(c["expected_fields"], actual)
    behaviour = last.get("behaviour", "error")
    # a numeric-check fallback still counts as "answered" for behaviour; it is scored separately below
    behaviour_for_score = "answer" if behaviour == "fallback" else behaviour
    hosts = pd.Series(LIVE_CALLS, dtype=str).value_counts().to_dict()

    return {
        "id": c["id"],
        "request": c["request"],
        "fields_correct": correct,
        "fields_total": len(FIELDS),
        "all_fields_correct": correct == len(FIELDS),
        "wrong_fields": ", ".join(wrong),
        "expected_behaviour": c["expected_behaviour"],
        "actual_behaviour": behaviour,
        "behaviour_correct": behaviour_for_score == c["expected_behaviour"],
        "number_check_passed": last.get("numcheck"),          # None when no answer was written
        "seconds": round(elapsed, 2),
        "llm_calls": len(llm.CALL_LOG),
        "llm_calls_live": sum(1 for _, cached in llm.CALL_LOG if not cached),
        "api_calls_live": len(LIVE_CALLS),
        "api_calls_by_host": json.dumps(hosts),
        "error": error,
        "reply": reply,
        "extracted": json.dumps(actual, default=str),
    }


def pct(x):
    return f"{100 * x:.0f}%"


def summary(df, run_date):
    n = len(df)
    answers = df[df.actual_behaviour.isin(["answer", "fallback"])]
    fu = df[df.expected_behaviour == "follow_up"]
    dec = df[df.expected_behaviour == "decline"]
    per_field = {f: 1 - df.wrong_fields.str.split(", ").apply(lambda w: f in w).mean() for f in FIELDS}

    lines = [
        f"# Task 7 evaluation ({n} requests, run {run_date})\n",
        "| Measure | Result |",
        "| --- | --- |",
        f"| Fields matching hand labels (all {len(FIELDS)} fields, averaged) | {pct(df.fields_correct.sum() / (n * len(FIELDS)))} |",
        f"| Requests with every field correct | {df.all_fields_correct.sum()} / {n} ({pct(df.all_fields_correct.mean())}) |",
        f"| Behaviour correct (answer / follow-up / decline) | {df.behaviour_correct.sum()} / {n} ({pct(df.behaviour_correct.mean())}) |",
        f"| Correctly asked a follow-up | {fu.behaviour_correct.sum()} / {len(fu)} |",
        f"| Correctly declined | {dec.behaviour_correct.sum()} / {len(dec)} |",
        f"| Answers passing the number check | {int((answers.number_check_passed == True).sum())} / {len(answers)} |",
        f"| Time per request: median / max (s) | {df.seconds.median():.1f} / {df.seconds.max():.1f} |",
        f"| LLM calls per request: mean (live, not cached) | {df.llm_calls.mean():.1f} ({df.llm_calls_live.mean():.1f}) |",
        f"| Live API calls per request: mean / max | {df.api_calls_live.mean():.1f} / {df.api_calls_live.max()} |",
        f"| Errors | {df.error.notna().sum()} |",
        "",
        "## Accuracy per field\n",
        "| Field | Correct |",
        "| --- | --- |",
        *[f"| {f} | {pct(v)} |" for f, v in per_field.items()],
        "",
        "## Failures (for the failure analysis)\n",
        "| id | Request | Wrong fields | Expected → actual behaviour |",
        "| --- | --- | --- | --- |",
    ]
    bad = df[(~df.all_fields_correct) | (~df.behaviour_correct) | df.error.notna()]
    for r in bad.itertuples():
        lines.append(f"| {r.id} | {r.request} | {r.wrong_fields or '-'} | "
                     f"{r.expected_behaviour} → {r.actual_behaviour} |")
    return "\n".join(lines) + "\n"

def same(field, got, exp):
    if got is None or exp is None:
        return got is None and exp is None
    if field in ("nights", "guests", "max_price_per_night", "month"):
        try:
            return float(got) == float(exp)
        except (TypeError, ValueError):
            return False
    if field == "city":
        ny = {"new york", "new york city", "nyc", "manhattan", "brooklyn"}
        g, e = str(got).strip().lower(), str(exp).strip().lower()
        return g == e or (g in ny and e in ny)
    return str(got).strip().lower() == str(exp).strip().lower()

def main():
    cases = json.loads((ROOT / "tests" / (sys.argv[1] if len(sys.argv) > 1 else "eval_requests.json")).read_text())
    rows = []
    for c in cases:
        cache.API_CALLS.clear(); llm.CALL_LOG.clear()
        t0 = time.time()
        reply, state, sources = handle_message(c["request"], new_state())
        elapsed = time.time() - t0
        got, exp, last = state["fields"], c["expected_fields"], state["last"]
        wrong = [k for k in SCORED if not same(k, got.get(k), exp.get(k))]
        rows.append({
            "id": c["id"], "request": c["request"],
            "fields_correct": len(SCORED) - len(wrong), "fields_total": len(SCORED),
            "wrong_fields": "; ".join(f"{k}: got {got.get(k)!r}, expected {exp.get(k)!r}" for k in wrong),
            "expected_behaviour": c["expected_behaviour"], "actual_behaviour": last["behaviour"],
            "behaviour_ok": last["behaviour"] == c["expected_behaviour"],
            "number_check_passed": last["numcheck"],
            "seconds": round(elapsed, 1),
            "llm_calls": len(llm.CALL_LOG),
            "api_calls_live": len(cache.API_CALLS),
        })
        print(rows[-1]["id"], rows[-1]["actual_behaviour"], rows[-1]["wrong_fields"] or "all fields ok")
    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / ("t7_evaluation_heldout.csv" if len(sys.argv) > 1 and sys.argv[1] != "eval_requests.json" else "t7_evaluation.csv"), index=False)
    print("\nField accuracy:", f"{df.fields_correct.sum()}/{df.fields_total.sum()}")
    print("Behaviour correct:", f"{df.behaviour_ok.sum()}/{len(df)}")
    ans = df[df.actual_behaviour.isin(["answer", "fallback"])]
    print("Number check passed:", f"{(ans.number_check_passed == True).sum()}/{len(ans)}")
    print("Median seconds:", df.seconds.median(), "| total live API calls:", df.api_calls_live.sum())

if __name__ == "__main__":
    main()
