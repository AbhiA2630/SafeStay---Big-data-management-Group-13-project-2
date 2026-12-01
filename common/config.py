"""Project-wide constants. Owner: everyone (change only by agreement)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"
RAW_DIR = ROOT / "data" / "raw"
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "outputs"

CITY = "New York"
GROUP = "Group13"

# NYPD complaint data (Socrata)
NYPD_URL = "https://data.cityofnewyork.us/resource/qgea-i56i.json"
NYPD_COLUMNS = [  # NO demographic fields, ever
    "cmplnt_num", "cmplnt_fr_dt", "addr_pct_cd", "ofns_desc",
    "law_cat_cd", "boro_nm", "latitude", "longitude",
]
DATE_FROM = "2022-01-01T00:00:00"
DATE_TO = "2024-12-31T23:59:59"

# Rough NYC bounding box (south, west, north, east) for cleaning and Overpass
NYC_BBOX = (40.49, -74.26, 40.92, -73.69)

# Precinct 116 opened in December 2024 (carved out of existing precincts), so it has
# almost no history: 242 reports in Dec 2024 vs <= 16 in any earlier month. Its averages and
# seasonal ratio are artifacts, so it is left out of rankings (Tasks 2, 3, 8). Its reports
# still count in city-wide totals (Task 6).
EXCLUDED_PRECINCTS = {116}

PRECINCTS_GEOJSON = DATA_DIR / "precincts.geojson"
PRECINCT_NAMES_CSV = DATA_DIR / "precinct_names.csv"   # hand-made: precinct,precinct_name
TEMPERATURE_CSV = DATA_DIR / "city_temperature.csv"

# Hotels
XOTELO_LOCATION_KEY = "g60763"  # New York
XOTELO_LIST_URL = "https://data.xotelo.com/api/list"
XOTELO_RATES_URL = "https://data.xotelo.com/api/rates"

# OpenStreetMap
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "SafeStay-CS4371-Group13/1.0 (student project)"

# LLMs
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-120b"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "openai/gpt-oss-120b:free"   # same model as Groq, free tier (backup only)
GEMINI_MODEL = "gemini-3.5-flash"

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
