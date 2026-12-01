"""Task 2: monthly precinct outlook. Owners: A (tables), C (LLM summary).

Run:  python -m tasks.t2_outlook --month 7
Outputs: outputs/t2_outlook_<month>.csv, outputs/t2_summary_<month>.md   (>= 2 months)
"""
import argparse

import pandas as pd

from common.config import OUT_DIR, MONTHS, EXCLUDED_PRECINCTS

import re

SYSTEM = """You write short, traveler-friendly summaries of New York police precinct data.
Rules:
- Write 3–4 sentences, in this order: areas with the most reported incidents, areas where incidents rise in this month, then the areas with the fewest.
- Round to whole numbers, except percentages, which keep one decimal.
- Mention at most 2 precincts per group.
- Always write "reported incidents", never just "incidents".
- Never mention the seasonal ratio or its value; say only that reported incidents "rise in {month}" for the rising group, using the month named in the user message.
- Don't add a concluding or general sentence; stop after the fewest group."""

BANNED = ["dangerous", "unsafe", "safe", "safer", "safest", "sketchy",
          "crime-ridden", "bad area", "avoid"]
BANNED_RE = re.compile(r"\b(" + "|".join(re.escape(w) for w in BANNED) + r")\b", re.I)

def load_monthly():
    df = pd.read_parquet(OUT_DIR / "neighbourhood_month.parquet")
    return df[~df["precinct"].isin(EXCLUDED_PRECINCTS)]


def precinct_metrics(month: int) -> pd.DataFrame:
    """One record for every observed precinct, also usable by the Task 8 map."""
    from numbers import Integral

    if isinstance(month, bool) or not isinstance(month, Integral) or not 1 <= month <= 12:
        raise ValueError("Month must be an integer from 1 through 12.")
    df = load_monthly()
    df = df[df["year"].between(2022, 2024)]
    if df.duplicated(["precinct", "year", "month"]).any():
        raise ValueError("Expected one row per precinct, year and month.")
    overall = df.groupby("precinct").agg(precinct_name=("precinct_name", "first"), all_total=("total", "sum"))
    chosen = df[df["month"] == month].groupby("precinct")[["total", "persons", "property"]].sum()
    # Fixed denominators include calendar periods with zero reports, even with an older sparse panel.
    result = overall.join(chosen.div(3).rename(columns={"total": "avg_month"}), how="left")
    for col in ("avg_month", "persons", "property"):
        result[col] = result[col].fillna(0)
    city = result["avg_month"].sum()
    result["share_pct"] = 100 * result["avg_month"] / city if city else 0.0
    baseline = result.pop("all_total") / 36
    result["seasonal_ratio"] = result["avg_month"].div(baseline.where(baseline > 0)).fillna(0)
    return result.reset_index()[["precinct", "precinct_name", "avg_month", "share_pct",
                                 "seasonal_ratio", "persons", "property"]]


def outlook(month: int) -> pd.DataFrame:
    metrics = precinct_metrics(month)
    lists = []
    for label, key, ascending in (("most", "avg_month", False), ("rising", "seasonal_ratio", False),
                                  ("fewest", "avg_month", True)):
        chosen = metrics.sort_values([key, "precinct"], ascending=[ascending, True]).head(5).copy()
        chosen.insert(2, "list", label)
        lists.append(chosen)
    return pd.concat(lists, ignore_index=True)


def write_outlook(month: int) -> pd.DataFrame:
    rows = outlook(month)
    name = MONTHS[month - 1].lower()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows.to_csv(OUT_DIR / f"t2_outlook_{name}.csv", index=False)
    return rows


def summarise(rows: pd.DataFrame, month: int, max_tries=2):
    """C: ask the LLM for a summary, number-check it. Returns (text or None, passed, bad_numbers)."""
    from common.llm import chat
    from common.numcheck import check_numbers

    csv = rows.round(2).to_csv(index=False)
    user = f"Month: {MONTHS[month - 1]} (averages over 2022-2024)\n\n{csv}\nWrite the summary."
    bad = []
    for attempt in range(max_tries):
        if attempt:
            user += f"\n\nYour previous answer used numbers not in the table: {bad}. Use only table numbers."
        text, _ = chat(SYSTEM.replace("{month}", MONTHS[month - 1]), user)
        ok, bad = check_numbers(text, csv, allowed={month, 2022, 2024, 3, 5})
        banned = BANNED_RE.findall(text)
        if banned:
            ok = False
            bad = bad + [f"banned word: {w}" for w in banned]
        if ok:
            return text, True, []
    return None, False, bad


def run(month: int):
    rows = write_outlook(month)
    name = MONTHS[month - 1].lower()
    text, ok, bad = summarise(rows, month)
    md = text if ok else f"_Summary failed the number check ({bad}); showing table only._\n\n```\n" + rows.to_csv(index=False) + "```"
    md += "\n\n_Source: NYPD complaint data 2022-2024 (NYC Open Data), processed by our Task 1 pipeline._\n"
    (OUT_DIR / f"t2_summary_{name}.md").write_text(md)
    return rows, text, ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", type=int, required=True)
    ap.add_argument("--tables-only", action="store_true", help="Write the numeric outlook without calling an LLM.")
    args = ap.parse_args()
    if args.tables_only:
        write_outlook(args.month)
    else:
        run(args.month)
