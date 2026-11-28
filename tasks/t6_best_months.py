"""Rank travel months using 2020–2024 NYC temperatures and 2022–2024 reported incidents."""
import csv
import math

import pandas as pd

from common.config import OUT_DIR, TEMPERATURE_CSV, MONTHS

W_TEMP, W_INC = 0.6, 0.4


def monthly_temperatures():
    """Stream the course CSV and retain twelve sums and observation counts."""
    sums = [0.0] * 12
    counts = [0] * 12
    with open(TEMPERATURE_CSV, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["City"].strip() != "New York" or row["State"].strip() != "New York":
                continue
            try:
                year, month, value = int(row["Year"]), int(row["Month"]), float(row["AvgTemperature"])
            except (ValueError, TypeError):
                continue
            if 2020 <= year <= 2024 and 1 <= month <= 12 and value != -99 and math.isfinite(value):
                sums[month - 1] += value
                counts[month - 1] += 1
    if not all(counts):
        raise ValueError("Expected at least one valid NYC temperature reading in each calendar month.")
    temps = pd.DataFrame({"month": range(1, 13), "avg_temp_f": [s/n for s, n in zip(sums, counts)]})
    return temps, counts


def normalise(series):
    spread = series.max() - series.min()
    return (series - series.min()) / spread if spread else series * 0.0


def best_months() -> pd.DataFrame:
    df, _ = monthly_temperatures()
    df["dist_from_70"] = (df["avg_temp_f"] - 70.0).abs()
    inc = pd.read_parquet(OUT_DIR / "neighbourhood_month.parquet",
                          columns=["precinct", "year", "month", "total"])
    inc = inc[inc["year"].between(2022, 2024)]
    if inc.duplicated(["precinct", "year", "month"]).any():
        raise ValueError("Duplicate precinct-months in the incident table.")
    city = inc.groupby(["year", "month"])["total"].sum()
    if set(city.index) != {(y, m) for y in range(2022, 2025) for m in range(1, 13)}:
        raise ValueError("Expected all 36 NYC year-months for the recommendation.")
    df["avg_incidents"] = df["month"].map(city.groupby(level="month").mean())
    df["score"] = W_TEMP * normalise(df["dist_from_70"]) + W_INC * normalise(df["avg_incidents"])
    df = df.sort_values(["score", "month"]).reset_index(drop=True)
    df["rank"] = range(1, len(df) + 1)
    df["month_name"] = [MONTHS[m - 1] for m in df["month"]]
    return df


def write_best_months():
    df = best_months()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_DIR / "t6_best_months.csv", index=False, float_format="%.6f")
    return df


if __name__ == "__main__":
    print(write_best_months().head(3)[["month_name", "avg_temp_f", "avg_incidents", "score"]].to_string(index=False))
