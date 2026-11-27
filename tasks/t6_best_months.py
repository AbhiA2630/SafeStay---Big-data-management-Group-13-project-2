"""Task 6: best month to visit (temperature + reported incidents). Owner: A.

Output: outputs/t6_best_months.csv  (month, avg_temp_f, dist_from_70, avg_incidents, score, rank)
Run:  python -m tasks.t6_best_months
"""
import pandas as pd

from common.config import OUT_DIR, TEMPERATURE_CSV, MONTHS

W_TEMP, W_INC = 0.6, 0.4   # TODO(A): justify these weights in the report


def best_months() -> pd.DataFrame:
    t = pd.read_csv(TEMPERATURE_CSV)
    t = t[(t.City == "New York") & t.Year.between(2020, 2024) & (t.AvgTemperature > -99)]
    temps = t.groupby("Month", as_index=False)["AvgTemperature"].mean() \
             .rename(columns={"Month": "month", "AvgTemperature": "avg_temp_f"})
    temps["dist_from_70"] = (temps.avg_temp_f - 70).abs()

    inc = pd.read_parquet(OUT_DIR / "neighbourhood_month.parquet")
    city = inc.groupby(["year", "month"], as_index=False)["total"].sum()   # city total per month
    city = city.groupby("month", as_index=False)["total"].mean().rename(columns={"total": "avg_incidents"})

    df = temps.merge(city, on="month")
    norm = lambda s: (s - s.min()) / (s.max() - s.min())
    df["score"] = W_TEMP * norm(df.dist_from_70) + W_INC * norm(df.avg_incidents)   # lower = better
    df["rank"] = df.score.rank(method="min").astype(int)
    df["month_name"] = [MONTHS[m - 1] for m in df.month]
    return df.sort_values("rank")


if __name__ == "__main__":
    df = best_months()
    df.round(2).to_csv(OUT_DIR / "t6_best_months.csv", index=False)
    print(df.head(3)[["month_name", "avg_temp_f", "avg_incidents", "score"]])
