# SafeStay NYC — CS4371 Group Project 2 (Group 13, New York)

An LLM-assisted trip planner for New York built on NYPD complaint data (Spark), Xotelo hotel prices,
OpenStreetMap attractions and the Homework 2/4 temperature data, served as a Streamlit web app.

## 1. Install

Requires Python 3.11 and Java 17 (for Spark).

```bash
# WSL / Ubuntu
sudo apt install openjdk-17-jdk python3.11-venv
# macOS
brew install openjdk@17 && export JAVA_HOME=$(/usr/libexec/java_home -v 17)

python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Windows users: clone inside the WSL home folder (`~/`), not `/mnt/c/`.

## 2. Environment variables

```bash
cp .env.example .env    # then fill in your own keys; .env is git-ignored
```

| Variable | Where to get it |
| --- | --- |
| `GROQ_API_KEY` | console.groq.com (main LLM, openai/gpt-oss-120b) |
| `GEMINI_API_KEY` | Google AI Studio (second model, Task 3) |
| `OPENROUTER_API_KEY` | openrouter.ai (backup only) |
| `SOCRATA_APP_TOKEN` | NYC Open Data developer settings |
| `SERPAPI_KEY` | serpapi.com (hotel backup, optional) |

## 3. Data you add by hand

- `data/city_temperature.csv` (Homework 2/4)
- `data/precincts.geojson` (NYPD Police Precincts, dataset y76i-bdw7, GeoJSON export)
- `data/precinct_names.csv` (precinct number → area name)
- `cache/` from the team Drive, to avoid repeating API calls

## 4. Run each task (from the repo root)

```bash
python -m tasks.t1_ingest --test && python -m tasks.t1_ingest   # Task 1 download
python -m tasks.t1_spark                                         # Task 1 Spark
python -m tasks.t2_outlook --month 7                             # Task 2 (also run --month 12)
python -m tasks.t3_llm_compare                                   # Task 3
python -m tasks.t4_hotels --check-in 2027-03-12 --nights 2 --guests 2 --max-price 150 [--live]
python -m tasks.t4_nearby --hotel-key <key1> --hotel-key <key2>
python -m tasks.t6_best_months                                   # Task 6
python -m tasks.t8_places --month 7 --max-price 200              # Task 8 (also another month)
python -m tasks.t7_eval                                          # Task 7
python -m tasks.t7_eval eval_heldout.json                       # Task 7 held-out set (run once)
python -m tasks.t5_transcripts                                   # Task 5 transcripts -> outputs/t5_transcripts.md
streamlit run app.py                                             # Task 5 web app, http://localhost:8501
```

The web app has three tabs: **Chat** (the assistant), **Map** (Task 8 places and hotels for a month and budget)
and **Demo steps** (the scripted demo: Task 2 outlook, Task 4 live then cached search, nearby hotels,
Task 6 best months and a Task 3 comparison).

## 4a. Tests

```bash
python -m pytest -q tests
```

`tests/try_*.py` are manual scripts that call the LLM; run them with `python -m tests.try_t5_conversation`.

## 5. Layout

```
common/   config, .env loader, cached HTTP, LLM client, number check, geometry
tasks/    one module per task
app.py    Streamlit app (chat + map pages)
cache/    saved API responses with timestamps
outputs/  every t*_ output file
tests/    unit tests and the hand-labelled Task 7 request sets
```

## 6. Rules we follow

- All API calls go through `common/cache.py` (saved with time received, 1 s between calls per service).
- No demographic fields from the NYPD data are requested or used.
- Every number shown comes from our data or an API response; LLM-only numbers are labelled as LLM estimates.
- AI assistance is disclosed in the report appendix, with full transcripts in `ai_transcripts/`.

[NYC data workflow](docs/ashwin_data.md) and [analysis results](docs/ashwin_report.md).
