"""Number check: every number in an LLM answer must appear in the data we sent. Owner: C.
Used by Tasks 2, 5 and 8.

Usage:
    ok, bad = check_numbers(summary_text, rows_sent, allowed={2024, 3})
"""
import json
import re

NUM_RE = re.compile(r"(?<![\w.])\$?-?\d[\d,]*(?:\.\d+)?(?:%|[kKmM]\b)?")

def numbers_in_text(text):
    out = []
    for tok in NUM_RE.findall(text):
        clean = tok.replace("$", "").replace(",", "").replace("%", "")
        mult = 1

        if clean.endswith(("k", "K")):
            mult = 1_000
            clean = clean[:-1]

        elif clean.endswith(("m", "M")):
            mult = 1_000_000
            clean = clean[:-1]

        try:
            out.append((tok, float(clean) * mult))
        except ValueError:
            pass

    return out

def numbers_in_payload(payload):
    """Collect every number in the rows/JSON we sent (as text, so it works for CSV too)."""
    text = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    text = re.sub(r"(\d)T(\d)", r"\1 \2", text)   # 2026-11-30T20:00 -> 2026-11-30 20:00
    # CSV and JSON we send never use thousands separators, so a comma there always separates
    # two values: "10,114,320.0" is 10 | 114 | 320.0, not 10,114,320.0.
    text = text.replace(",", " ")
    return {v for _, v in numbers_in_text(text)}


def _matches(x, allowed):
    for a in allowed:
        if x == a:
            return True
        # rounding: 12.46 may be written 12.5 or 12; 0.1234 share may be written 12.3%
        for cand in (a, a * 100):
            for nd in (0, 1, 2):
                if round(cand, nd) == x:
                    return True
    return False


def check_numbers(text, payload, allowed=()):
    """Returns (passed, offending_tokens).
    allowed: extra numbers that are fine to mention (month number, year asked, nights, guests, 1, 2 km)."""
    source = numbers_in_payload(payload) | {float(a) for a in allowed}
    bad = [tok for tok, x in numbers_in_text(text) if not _matches(x, source)]
    return (len(bad) == 0, bad)


if __name__ == "__main__":
    rows = [{"precinct": 14, "avg_month": 812.33, "share_pct": 6.1}]
    print(check_numbers("Precinct 14 averaged 812 reported incidents (6.1% of the city).", rows))
    print(check_numbers("Precinct 14 averaged 900 reported incidents.", rows))
