# New York incident data and month recommendations

Run commands from the repository root with the team's Python environment active. Java 17 and the packages in `requirements.txt` provide local Spark. Set `SOCRATA_APP_TOKEN` in your local, Git-ignored `.env` for live NYC Open Data calls.

| Command | What it produces |
|---|---|
| `python -m tasks.t1_ingest --test` | Ten January 2022 complaints and an offline cache-replay check. |
| `python -m tasks.t1_ingest --fetch-only` | Timestamped cached response pages and the three-year page list under `data/raw/`. |
| `python -m tasks.t1_ingest --from-cache` | Validated `data/raw/nypd_2022_2024.parquet`. |
| `python -m tasks.t1_spark` | The precinct-month Parquet, cleaning counts and observed offence crosswalk under `outputs/`. |
| `python -m tasks.ashwin_handoff` | July/December numeric outlooks, 12 ranked months, report text under `docs/` and a small review ZIP under `outputs/`. |
| `python -m tasks.t2_outlook --month 7 --tables-only` | The numeric outlook for another run. Any month from 1 through 12 works. |
| `python -m tasks.t2_outlook --month 7` | The table plus the LLM summary and number check managed by the LLM lane. |
| `python -m tasks.t6_best_months` | Writes the Task 6 CSV and prints the top three. |

The Spark cleaner uses the geography lane's `common.geo.precinct_of(lon, lat)` on distinct locations. If the team's precinct GeoJSON is absent, the cleaner obtains the official polygon data through `common.cache.cached_get`, writes the shared boundary file and records a UTC receipt. The reported precinct ID stays attached to each retained complaint. The names in `data/precinct_names.csv` are short representative area labels from NYPD precinct profiles. [NYPD directory](https://www.nyc.gov/site/nypd/bureaus/patrol/precincts-landing.page) · [DCP precinct boundaries](https://data.cityofnewyork.us/d/y76i-bdw7).

`tasks.t2_outlook.outlook(month)` returns the 15 ranked records for Abhi. `precinct_metrics(month)` in the same module returns every precinct for Chris's attraction and neighbourhood joins. `tasks.t6_best_months.best_months()` returns 12 rows in rank order. Column definitions, source dates, category mapping, scoring rule and results are in the generated `docs/ashwin_report.md`.

Share the processed table and CSVs with the team. The raw Parquet is a directory of part files. Transfer the complete directory through the team's Drive. Exclude raw incidents and credentials from Git and the course submission ZIP. The course asks for a link to a response cache larger than 200 MB. The generated `outputs/ashwin_review.zip` is a transfer copy. Stage the individual deliverables on the branch.

### AI-use appendix and transcripts

| Member and tool | Work to disclose | Checks to document |
|---|---|---|
| Ashwin, Gemini | Reviewed the January 2022 smoke test in `tasks/t1_ingest.py`, the cache helper and reading only full-run page paths into Spark. | Compare Gemini's suggested return values with the repository's actual `(rows, meta)` pair. Record the cache result you observed. |
| Ashwin, ChatGPT | Helped set up the branch and drafted the ingestion, Spark cleaning, lookup tables, Task 2 and Task 6 numeric code, and report-generation code. | Record the checks you ran yourself, including the raw/API counts, cleaning and category totals, and a monthly result you inspected. Describe any changes you made. |

Save the complete, unedited chats as separate PDFs under `ai_transcripts/`. Use names such as `Ashwin-Gemini-01.pdf` and `Ashwin-ChatGPT-01.pdf`. Increment the number for each additional chat with that tool and check that long code blocks appear in the PDF.
