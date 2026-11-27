"""Task 1a: download NYPD complaints 2022-2024 via Socrata, save raw Parquet. Owner: A.

Run:  python -m tasks.t1_ingest --test        (10 rows, check fields)
      python -m tasks.t1_ingest               (full download, resumable)
"""
import argparse
import json

import pandas as pd

from common.cache import cached_get
from common.config import NYPD_URL, NYPD_COLUMNS, DATE_FROM, DATE_TO, RAW_DIR
from common.env import get_key

PAGE_SIZE = 50_000


def fetch_page(offset, limit=PAGE_SIZE):
    params = {
        "$select": ",".join(NYPD_COLUMNS),          # no demographic fields
        "$where": f"cmplnt_fr_dt between '{DATE_FROM}' and '{DATE_TO}'",
        "$order": "cmplnt_num",                      # stable paging: pages don't overlap
        "$limit": limit,
        "$offset": offset,
    }
    headers = {"X-App-Token": get_key("SOCRATA_APP_TOKEN", required=False)}
    rows, meta = cached_get("nypd", NYPD_URL, params=params, headers=headers, timeout=300)
    return rows, meta


def count_rows():
    """TODO(A): one $select=count(*) call with the same $where, to know how many pages to expect."""
    raise NotImplementedError


def download_all():
    offset, frames = 0, []
    while True:
        rows, meta = fetch_page(offset)
        print(f"offset={offset:>9} rows={len(rows):>6} cached={meta['from_cache']}")
        if not rows:
            break
        frames.append(pd.DataFrame(rows))
        offset += PAGE_SIZE
    df = pd.concat(frames, ignore_index=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out = RAW_DIR / "nypd_2022_2024.parquet"
    df.to_parquet(out, index=False)
    print(f"saved {len(df):,} rows -> {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        rows, meta = fetch_page(0, limit=10)
        print(json.dumps(rows[:3], indent=2), meta)
    else:
        download_all()
