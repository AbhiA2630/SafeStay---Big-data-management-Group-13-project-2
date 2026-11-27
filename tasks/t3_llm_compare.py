"""Task 3: what LLMs claim about crime by precinct, checked against our data. Owner: C.

Runs 4 experiments: {groq, gemini} x {no data, with data}.
Outputs: outputs/t3_llm_answers.json, outputs/t3_comparison.csv, outputs/t3_metrics.txt
Run:  python -m tasks.t3_llm_compare
"""
import json
import statistics

import pandas as pd

from common.config import OUT_DIR
from common.llm import chat_json

SYSTEM = """You rate New York City police precincts by reported incidents.
Return ONLY JSON: a list of objects {"precinct": <int>, "rating": <1-5>, "est_incidents_per_month": <number>}.
1 = fewest reported incidents, 5 = most. Include every precinct listed, once."""


def real_averages() -> pd.DataFrame:
    """Monthly average total per precinct over 2022-2024 -> columns precinct, precinct_name, real_avg."""
    df = pd.read_parquet(OUT_DIR / "neighbourhood_month.parquet")
    return (df.groupby(["precinct", "precinct_name"], as_index=False)["total"].mean()
              .rename(columns={"total": "real_avg"}))


def build_prompt(real: pd.DataFrame, with_data: bool) -> str:
    listing = "\n".join(f"{r.precinct} ({r.precinct_name})" for r in real.itertuples())
    msg = f"Precincts:\n{listing}\n"
    if with_data:
        msg += "\nMonthly average reported incidents 2022-2024 (CSV):\n" + real.round(1).to_csv(index=False)
    return msg + "\nReturn the JSON."


def validate(answer, real_ids):
    """TODO(C): return (clean_rows, skipped_ids, invented_ids, errors).
    Check: list of dicts; precinct int; rating int 1..5; estimate number >= 0; no duplicates."""
    raise NotImplementedError


def rank(values):
    """Average ranks (ties share the mean rank) - needed for Spearman."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(x, y):
    rx, ry = rank(x), rank(y)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sx = sum((a - mx) ** 2 for a in rx) ** 0.5
    sy = sum((b - my) ** 2 for b in ry) ** 0.5
    return cov / (sx * sy)


def metrics(merged: pd.DataFrame, skipped, invented) -> dict:
    """TODO(C): spearman(rating, real_avg), top-5 overlap (LLM top 5 by estimate or rating vs real top 5),
    median absolute % error of est_incidents_per_month, counts of skipped and invented."""
    raise NotImplementedError


def main():
    real = real_averages()
    answers, rows, report = {}, [], []
    for provider in ("groq", "gemini"):
        for with_data in (False, True):
            tag = f"{provider}_{'with' if with_data else 'no'}_data"
            obj, raw, _ = chat_json(SYSTEM, build_prompt(real, with_data), provider=provider)
            answers[tag] = raw
            # TODO(C): validate, merge with real, compute metrics, append to rows/report
    (OUT_DIR / "t3_llm_answers.json").write_text(json.dumps(answers, indent=2))
    # pd.DataFrame(rows).to_csv(OUT_DIR / "t3_comparison.csv", index=False)
    # (OUT_DIR / "t3_metrics.txt").write_text("\n".join(report))


if __name__ == "__main__":
    main()
