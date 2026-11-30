"""Task 3: what LLMs claim about crime by precinct, checked against our data. Owner: C.

Runs 4 experiments: {groq, gemini} x {no data, with data}.
Outputs: outputs/t3_llm_answers.json, outputs/t3_comparison.csv, outputs/t3_metrics.txt
Run:  python -m tasks.t3_llm_compare
"""
import json
import statistics
import re

from numpy import real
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

def to_int(value):
    """14, 14.0, '14', 'Precinct 14' -> 14.  Anything else -> None."""
    if type(value) is int:
        return value
    if type(value) is float and value.is_integer():
        return int(value)
    if isinstance(value, str):
        m = re.fullmatch(r"\s*(?:precinct\s*)?(\d+)\s*", value, re.I)
        if m:
            return int(m.group(1))
    return None


def validate(answer, real_ids):
    """Return clean rows, skipped IDs, invented IDs and errors."""
    clean_rows = []
    invented_ids = set()
    errors = []
    seen = set()
    real_ids = set(real_ids)
        # LLMs often wrap the list: {"precincts": [...]}
    if isinstance(answer, dict):
        lists = [v for v in answer.values() if isinstance(v, list)]
        if len(lists) == 1:
            answer = lists[0]
            errors.append("answer was wrapped in an object; unwrapped it")
    if not isinstance(answer, list):
        errors.append("answer is not a list")
        return [], sorted(real_ids), [], errors
    for row in answer:
        if not isinstance(row, dict):
            errors.append("Row is not a dictionary")
            continue

        precinct = to_int(row.get("precinct"))
        rating = to_int(row.get("rating"))
        estimate = row.get("est_incidents_per_month")

        if type(precinct) is not int:
            errors.append(f"Invalid precinct: {precinct}")
            continue

        if precinct not in real_ids:
            invented_ids.add(precinct)
            continue

        if precinct in seen:
            errors.append(f"Duplicate precinct: {precinct}")
            continue

        if rating is None or not 1 <= rating <= 5:
            errors.append(f"Invalid rating for precinct {precinct}: {row.get('rating')!r}")
            print("DEBUG", precinct, repr(row.get("rating")), "->", rating)
            continue

        if (type(estimate) not in (int, float)
                or not 0 <= estimate < float("inf")):
            errors.append(f"Invalid estimate for precinct {precinct}")
            continue

        seen.add(precinct)

        clean_rows.append({
            "precinct": precinct,
            "rating": rating,
            "est_incidents_per_month": estimate
        })

    skipped_ids = real_ids - seen
    return clean_rows, sorted(skipped_ids), sorted(invented_ids), errors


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
    valid = merged.dropna(
        subset=["rating", "est_incidents_per_month", "real_avg"]
    )

    # Spearman rank correlation
    correlation = None

    if (len(valid) >= 2
            and valid["rating"].nunique() > 1
            and valid["real_avg"].nunique() > 1):

        correlation = spearman(
            valid["rating"].tolist(),
            valid["real_avg"].tolist()
        )

    # Top-5 overlap
    real_top5 = set(
        merged.sort_values(
            ["real_avg", "precinct"],
            ascending=[False, True]
        ).head(5)["precinct"]
    )

    llm_top5 = set(
        valid.sort_values(
            ["est_incidents_per_month", "precinct"],
            ascending=[False, True]
        ).head(5)["precinct"]
    )

    overlap = len(real_top5 & llm_top5)

    # Median absolute percentage error
    percentage_errors = []

    for row in valid.itertuples():
        if row.real_avg > 0:
            error = (
                abs(row.est_incidents_per_month - row.real_avg)
                / row.real_avg
            ) * 100

            percentage_errors.append(error)

    median_error = (
        statistics.median(percentage_errors)
        if percentage_errors else None
    )

    return {
        "spearman": correlation,
        "top5_overlap": overlap,
        "median_percentage_error": median_error,
        "skipped_count": len(skipped),
        "invented_count": len(invented)
    }


def main():
    real = real_averages()
    answers, rows, report = {}, [], []

    real_ids = set(real["precinct"])

    for provider in ("groq", "gemini"):
        for with_data in (False, True):
            tag = f"{provider}_{'with' if with_data else 'no'}_data"

            try:
                obj, raw, meta = chat_json(SYSTEM, build_prompt(real, with_data), provider=provider)
            except Exception as e:
                answers[tag] = f"ERROR: {e}"
                report.append(f"\nExperiment: {tag}\nFAILED: {e}")
                print(f"Failed: {tag}: {e}")
                continue

            answers[tag] = raw

            # Validate LLM predictions
            clean_rows, skipped, invented, errors = validate(
                obj, real_ids
            )

            # Convert valid predictions into a DataFrame
            predictions = pd.DataFrame(
                clean_rows,
                columns=[
                    "precinct",
                    "rating",
                    "est_incidents_per_month"
                ]
            )

            # Merge predictions with actual data
            merged = real.merge(
                predictions,
                on="precinct",
                how="left"
            )

            # Calculate evaluation metrics
            results = metrics(merged, skipped, invented)

            # Identify the experiment and actual provider
            merged["experiment"] = tag
            merged["provider"] = meta.get("fallback", provider)
            merged["with_data"] = with_data

            # Save comparison rows
            rows.extend(merged.to_dict(orient="records"))

            # Build metrics report
            report.append(f"\nExperiment: {tag}")
            report.append(
                f"Actual provider: {meta.get('fallback', provider)}"
            )

            for name, value in results.items():
                report.append(f"{name}: {value}")

            report.append(f"Skipped precincts: {skipped}")
            report.append(f"Invented precincts: {invented}")
            report.append(f"Validation errors: {errors}")

            print(f"Completed: {tag}")
            print(results)

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    (OUT_DIR / "t3_llm_answers.json").write_text(
        json.dumps(answers, indent=2)
    )

    pd.DataFrame(rows).to_csv(
        OUT_DIR / "t3_comparison.csv",
        index=False
    )

    (OUT_DIR / "t3_metrics.txt").write_text(
        "\n".join(report)
    )

if __name__ == "__main__":
    main()
