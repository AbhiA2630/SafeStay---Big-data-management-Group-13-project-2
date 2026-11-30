"""Task 2: monthly precinct outlook. Owners: A (tables), C (LLM summary).

Run:  python -m tasks.t2_outlook --month 7
Outputs: outputs/t2_outlook_<month>.csv, outputs/t2_summary_<month>.md   (>= 2 months)
"""
import argparse

import pandas as pd

from common.config import OUT_DIR, MONTHS
from common.llm import chat
from common.numcheck import check_numbers

SYSTEM = """You write short, traveler-friendly summaries of New York police precinct data.
Rules:
- Write 3–4 sentences, in this order: areas with the most reported incidents, areas where incidents rise in this month, then the areas with the fewest.
- Round to whole numbers, except percentages, which keep one decimal.
- Mention at most 2 precincts per group.
- Handle the seasonal ratio with your choice of option A or B.
- Always write "reported incidents", never just "incidents".
- Never mention the seasonal ratio or its value; say only that incidents "rise in July" for the rising group.
- Don't add a concluding or general sentence; stop after the fewest group."""


def load_monthly():
    return pd.read_parquet(OUT_DIR / "neighbourhood_month.parquet")


def outlook(month: int) -> pd.DataFrame:
    """TODO(A): return the 15 rows (5 most, 5 rising, 5 fewest).
    Columns: precinct, precinct_name, list, avg_month, share_pct, seasonal_ratio, persons, property
      avg_month      = mean of total for this month over 2022-2024
      share_pct      = avg_month / city avg for this month * 100
      seasonal_ratio = avg_month / precinct's average over all 36 months
      persons/property = averages for this month
    """
    df = load_monthly()
    raise NotImplementedError


def summarise(rows: pd.DataFrame, month: int, max_tries=2):
    """C: ask the LLM for a summary, number-check it. Returns (text or None, passed, bad_numbers)."""
    csv = rows.round(2).to_csv(index=False)
    user = f"Month: {MONTHS[month - 1]} (averages over 2022-2024)\n\n{csv}\nWrite the summary."
    bad = []
    for attempt in range(max_tries):
        if attempt:
            user += f"\n\nYour previous answer used numbers not in the table: {bad}. Use only table numbers."
        text, _ = chat(SYSTEM, user)
        ok, bad = check_numbers(text, csv, allowed={month, 2022, 2024, 3, 5})
        if ok:
            return text, True, []
    return None, False, bad


def run(month: int):
    rows = outlook(month)
    name = MONTHS[month - 1].lower()
    rows.to_csv(OUT_DIR / f"t2_outlook_{name}.csv", index=False)
    text, ok, bad = summarise(rows, month)
    md = text if ok else f"_Summary failed the number check ({bad}); showing table only._\n\n```\n" + rows.to_csv(index=False) + "```"
    md += "\n\n_Source: NYPD complaint data 2022-2024 (NYC Open Data), processed by our Task 1 pipeline._\n"
    (OUT_DIR / f"t2_summary_{name}.md").write_text(md)
    return rows, text, ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", type=int, required=True)
    run(ap.parse_args().month)
