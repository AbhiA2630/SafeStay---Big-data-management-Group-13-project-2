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


def fetch_page(offset, limit=PAGE_SIZE, *, where=None):
    params = {
        "$select": ",".join(NYPD_COLUMNS),          # no demographic fields
        "$where": where or f"cmplnt_fr_dt between '{DATE_FROM}' and '{DATE_TO}'",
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
        from unittest.mock import patch

        january = (
            "cmplnt_fr_dt >= '2022-01-01T00:00:00' "
            "AND cmplnt_fr_dt < '2022-02-01T00:00:00'"
        )
        rows, first = fetch_page(0, limit=10, where=january)
        if len(rows) != 10 or not all((r.get("cmplnt_fr_dt") or "").startswith("2022-01-") for r in rows):
            raise ValueError("Expected 10 January 2022 complaints.")

        with patch("common.cache.requests.request", side_effect=AssertionError("Unexpected HTTP call")) as http:
            replay, second = fetch_page(0, limit=10, where=january)
            http.assert_not_called()
        if not second["from_cache"] or replay != rows or second["received_at"] != first["received_at"]:
            raise ValueError("Cache replay did not match the original.")

        print(json.dumps({"january_rows": len(rows), "first_from_cache": first["from_cache"],
                          "second_from_cache": second["from_cache"], "replay_http_calls": http.call_count,
                          "received_at": second["received_at"]}, indent=2))
    else:
        download_all()
