"""Generate the two Task 2 tables, Task 6 ranking and Ashwin's report sections from verified outputs."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

from common.config import MONTHS, OUT_DIR, TEMPERATURE_CSV
from tasks.t2_outlook import load_monthly, precinct_metrics, write_outlook
from tasks.t6_best_months import monthly_temperatures, write_best_months

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "ashwin_report.md"
SOURCES = {
    "complaints": "https://data.cityofnewyork.us/d/qgea-i56i",
    "polygons": "https://data.cityofnewyork.us/d/y76i-bdw7",
    "names": "https://www.nyc.gov/site/nypd/bureaus/patrol/precincts-landing.page",
    "new_precinct": "https://www.nyc.gov/mayors-office/news/2024/12/mayor-adams-nypd-commissioner-tisch-ddc-commissioner-foley-open-new-116th-precinct-station-house",
}


def table(headers, records):
    def row(values):
        return "| " + " | ".join(str(x).replace("|", "\\|") for x in values) + " |"
    return "\n".join([row(headers), row(["---"] * len(headers)), *[row(r) for r in records]])


def main():
    panel = load_monthly()
    if (panel.duplicated(["precinct", "year", "month"]).any()
            or not panel.groupby("precinct").size().eq(36).all()
            or panel["precinct_name"].isna().any()
            or not panel["total"].eq(panel[["persons", "property", "other"]].sum(axis=1)).all()):
        raise ValueError("The Task 1 precinct-month file failed the handoff checks.")
    retained = int(panel["total"].sum())
    mapping = pd.read_csv(OUT_DIR / "t1_offence_mapping.csv", keep_default_na=False)
    if int(mapping["retained_reports"].sum()) != retained:
        raise ValueError("The offence mapping and precinct table give different totals.")

    groups = []
    for month in (7, 12):
        rows = write_outlook(month)
        metrics = precinct_metrics(month)
        if (rows["list"].value_counts().to_dict() != {"most": 5, "rising": 5, "fewest": 5}
                or rows.duplicated(["list", "precinct"]).any()
                or abs(metrics["share_pct"].sum() - 100) > 0.000001):
            raise ValueError(f"Task 2 failed its row or city-share checks for month {month}.")
        for label in ("most", "rising", "fewest"):
            subset = rows[rows["list"] == label]
            leader = subset.iloc[0]
            groups.append([MONTHS[month - 1], label, ", ".join(str(x) for x in subset["precinct"]),
                           f"{int(leader.precinct)} ({leader.precinct_name})",
                           f"{leader.avg_month:,.2f}", f"{leader.share_pct:.4f}%", f"{leader.seasonal_ratio:.3f}",
                           f"{leader.persons:,.2f}", f"{leader.property:,.2f}"])

    ranked = write_best_months()
    if (len(ranked) != 12 or ranked["rank"].tolist() != list(range(1, 13))
            or not ranked["score"].is_monotonic_increasing or ranked.isna().any().any()):
        raise ValueError("The Task 6 month ranking failed validation.")
    leaders = [[r.rank, r.month_name, f"{r.avg_temp_f:.2f}", f"{r.dist_from_70:.2f}",
                f"{r.avg_incidents:,.2f}", f"{r.score:.4f}"] for r in ranked.head(3).itertuples()]
    _, observations = monthly_temperatures()
    digest = hashlib.sha256(Path(TEMPERATURE_CSV).read_bytes()).hexdigest()
    date_used = datetime.now(timezone.utc).date().isoformat()
    label_rows = []
    for category in ("persons", "property", "other"):
        labels = mapping.loc[mapping["category"].eq(category), "ofns_desc"].sort_values().tolist()
        for start in range(0, len(labels), 4):
            label_rows.append([category, " · ".join(labels[start:start+4])])
    by_category = mapping.groupby("category")["retained_reports"].sum()
    t1_summary = (OUT_DIR / "t1_summary.txt").read_text(encoding="utf-8").strip()
    sections = [
        "# SafeStay NYC | Data, Spark and monthly results",
        "## Sources and cleaning",
        t1_summary,
        f"The incident study uses the reported occurrence start date and the complaint's recorded precinct. "
        f"The geographic filter uses the city's precinct polygons. [NYPD complaints]({SOURCES['complaints']}) · "
        f"[NYC precinct boundaries]({SOURCES['polygons']}).",
        "We projected eight source fields and retrieved raw pages in a fixed order. Complaint number is the first "
        "sort key, followed by Socrata's row ID to break ties. We checked page lengths and the end of the result "
        "set, then compared the persisted raw Parquet count with the API count before removing rows.",
        "Spark trimmed complaint IDs and removed duplicate copies. For conflicting copies it preferred valid "
        "dates, recognised precincts and usable coordinates, then used a fixed field order to resolve ties. "
        "After the bounding-box check, we ran the team's ray-casting test once per distinct coordinate pair. "
        "We kept the reported precinct for each point inside the city, including points whose coordinates fell "
        "in a different current precinct.",
        f"The name lookup uses short area labels from NYPD precinct profiles consulted on November 27, 2026. "
        f"A precinct may include several neighbourhoods. [NYPD precinct directory]({SOURCES['names']}).",
        "## Offence mapping and Spark aggregation",
        "We matched the normalised NYPD offence description to the project crosswalk. Each report enters one "
        "category. The persons group includes robbery and homicide. The property group includes forgery, fraud "
        "and both spellings of the other-theft label. Broad or unlisted labels enter other. The missing-label "
        "group contributes to totals and is excluded from the top-three offence ranking.",
        table(["Category", "Retained reports"], [[k, f"{int(by_category.get(k, 0)):,}"] for k in ("persons","property","other")]),
        table(["Category", "Exact NYPD labels observed in this extract"], label_rows),
        "Within each precinct, year and month, Spark counted the reports in each category and ranked known offence "
        "types by frequency, breaking ties alphabetically. After grouping, it sorted the collected rank–label "
        "pairs before joining their labels into a single string. Each observed precinct has all 36 calendar "
        "months. Cells with zero recorded reports have zero counts and an empty offence list.",
        "## Task 2 | July and December outlook",
        "For each precinct, the chosen-month average is its total for that calendar month divided by three. "
        "City share divides this average by the sum across precincts. The seasonal ratio divides the chosen-month "
        "average by that precinct's 36-month average. A ratio above one means more reports than in its typical "
        "month. The persons and property columns give average reports in the chosen month. "
        "Equal list scores are ordered by the lower precinct number. One precinct can appear in several lists.",
        table(["Month", "List", "Five precincts in order", "First precinct", "First avg.", "City share",
               "Seasonal ratio", "Persons avg.", "Property avg."], groups),
        "## Task 6 | Best month to visit",
        f"The course-provided city_temperature.csv supplied {sum(observations):,} valid NYC daily readings "
        f"for 2020–2024. We processed the provided copy on {date_used} UTC. The file supplies no original "
        f"download timestamp. Its SHA-256 is `{digest}`.",
        "We averaged the available daily Fahrenheit readings by calendar month and excluded the −99 missing-value "
        "code. For incidents, we first summed the precincts within each year and month, then averaged the three "
        "citywide totals. For each month we rescaled both distance from 70 °F and average incidents to 0–1 using "
        "the minimum and maximum across all 12 months. A constant component contributes zero. "
        "Score = 0.60 × rescaled temperature distance + 0.40 × rescaled incidents. Lower scores rank first, "
        "with calendar month breaking exact ties. We gave comfort the larger weight because a traveler can "
        "choose the weather they prefer. The incident measure adds historical context and has no visitor-exposure adjustment.",
        table(["Rank", "Month", "Avg. °F", "Distance from 70 °F", "Avg. city incidents", "Score"], leaders),
        f"For a traveler who prefers temperatures near 70 °F, the first-ranked month under these weights is "
        f"{ranked.iloc[0].month_name}, followed by {ranked.iloc[1].month_name} and {ranked.iloc[2].month_name}.",
        "## Responsible use and limitations",
        "These counts describe complaints reported to NYPD. The number of visitors and residents, willingness "
        "to report, policing practices and recording conventions can differ across precincts. We have no "
        "visitor-specific exposure denominator, and dropping records with missing locations can affect areas "
        "unevenly. These data cannot estimate an individual traveler's probability of experiencing an incident.",
        f"Precinct 116 opened on December 18, 2024. A small total or a large seasonal ratio for that precinct "
        f"can reflect its short reporting history. A zero for an earlier month means the cleaned dataset has no "
        f"row for that precinct ID and month. [NYC announcement]({SOURCES['new_precinct']}).",
        "## Contribution",
        table(["Team member", "Contribution"], [["Ashwin Vijay Krishna", "NYPD ingestion, cache and count checks, "
              "Spark cleaning, category and precinct lookups, Task 2 numeric tables, Task 6 ranking and data report sections."]]),
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    print("T2 PASS | July=15 rows | December=15 rows")
    print("T6 PASS | Top three: " + ", ".join(ranked["month_name"].head(3)))

    # This small transfer bundle contains only the processed outputs and report section.
    bundle = Path(OUT_DIR) / "ashwin_review.zip"
    with ZipFile(bundle, "w", ZIP_DEFLATED) as z:
        for name in ("neighbourhood_month.parquet", "t1_summary.txt", "t1_offence_mapping.csv",
                     "t2_outlook_july.csv", "t2_outlook_december.csv", "t6_best_months.csv"):
            z.write(OUT_DIR / name, arcname="outputs/" + name)
        z.write(REPORT, arcname="docs/ashwin_report.md")
    print(f"HANDOFF READY | {panel['precinct'].nunique()} precincts | {retained:,} retained reports")
    print(f"Report text: {REPORT}")
    print(f"Review ZIP: {bundle}")


if __name__ == "__main__":
    main()
