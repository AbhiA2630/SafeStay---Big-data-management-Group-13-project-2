"""Task 1a: cache NYC complaint pages and write the validated 2022–2024 raw Parquet.

From the repository root:
    python -m tasks.t1_ingest --test         # January 10-row cache test
    python -m tasks.t1_ingest --fetch-only   # download and count, no Spark needed
    python -m tasks.t1_ingest --from-cache   # build Parquet offline from those pages
    python -m tasks.t1_ingest                # both production steps
"""
import argparse
import json
import os
import tempfile
from pathlib import Path

from common.cache import cached_get
from common.config import NYPD_URL, NYPD_COLUMNS, RAW_DIR
from common.env import get_key

PAGE_SIZE = 50_000
ROOT = Path(__file__).resolve().parents[1]
FULL_WHERE = (
    "cmplnt_fr_dt >= '2022-01-01T00:00:00' "
    "AND cmplnt_fr_dt < '2025-01-01T00:00:00'"
)
# The system row ID breaks ties in the reported complaint number.
FULL_ORDER = "cmplnt_num, :id"


def nypd_get(params):
    token = get_key("SOCRATA_APP_TOKEN", required=False)
    headers = {"X-App-Token": token} if token else {}
    try:
        return cached_get("nypd", NYPD_URL, params=params, headers=headers, timeout=300)
    except json.JSONDecodeError:
        # A previous download may have stopped while the shared cache was writing this page.
        return cached_get("nypd", NYPD_URL, params=params, headers=headers, timeout=300, refresh=True)


def fetch_page(offset, limit=PAGE_SIZE, *, where=None, order="cmplnt_num"):
    params = {
        "$select": ",".join(NYPD_COLUMNS),
        "$where": where or FULL_WHERE,
        "$order": order,
        "$limit": limit,
        "$offset": offset,
    }
    return nypd_get(params)


def count_rows(where=FULL_WHERE):
    data, _ = nypd_get({"$select": "count(*) as n", "$where": where})
    return int(data[0]["n"])


def collect_pages():
    print("Getting the NYC source count for 2022–2024...", flush=True)
    expected = count_rows()
    if expected <= 0:
        raise ValueError("The three-year source count is empty.")
    pages = []
    for offset in range(0, expected, PAGE_SIZE):
        rows, meta = fetch_page(offset, limit=PAGE_SIZE, where=FULL_WHERE, order=FULL_ORDER)
        size = min(PAGE_SIZE, expected - offset)
        if not isinstance(rows, list) or len(rows) != size:
            raise ValueError(f"Unexpected page size at offset {offset}; expected {size}.")
        pages.append({"offset": offset, "rows": size, "received_at": meta["received_at"],
                      "path": os.path.relpath(Path(meta["path"]).resolve(), ROOT)})
        print(f"{offset + size:,}/{expected:,} | cached={meta['from_cache']}", flush=True)
        del rows

    tail, _ = fetch_page(expected, limit=1, where=FULL_WHERE, order=FULL_ORDER)
    if tail != []:
        raise ValueError("NYC returned another row beyond the source count. Check for a changed dataset.")
    manifest = {"url": NYPD_URL, "where": FULL_WHERE, "order": FULL_ORDER,
                "columns": list(NYPD_COLUMNS), "page_size": PAGE_SIZE,
                "expected_rows": expected, "pages": pages}
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=RAW_DIR, encoding="utf-8", delete=False) as tmp:
        temporary = Path(tmp.name)
        try:
            json.dump(manifest, tmp, indent=2)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(RAW_DIR / "nypd_2022_2024_pages.json")
    finally:
        temporary.unlink(missing_ok=True)
    print(f"PAGES PASS | rows={expected:,} | pages={len(pages)}", flush=True)
    return manifest


def page_paths(manifest):
    expected = manifest["expected_rows"]
    pages = manifest["pages"]
    if (manifest["url"] != NYPD_URL or manifest["where"] != FULL_WHERE
            or manifest["order"] != FULL_ORDER or manifest["columns"] != list(NYPD_COLUMNS)
            or manifest["page_size"] != PAGE_SIZE or expected <= 0):
        raise ValueError("The saved page list belongs to a different query. Run --fetch-only.")
    if [p["offset"] for p in pages] != list(range(0, expected, PAGE_SIZE)):
        raise ValueError("The saved list is missing or repeating page offsets.")
    if any(p["rows"] != min(PAGE_SIZE, expected - p["offset"]) for p in pages):
        raise ValueError("A page length differs from the source count.")
    paths = [(ROOT / p["path"]).resolve() for p in pages]
    if len(set(paths)) != len(paths):
        raise ValueError("Two offsets refer to the same cached page.")
    return paths


def build_parquet(manifest):
    from pyspark.sql import SparkSession, functions as F, types as T

    paths = page_paths(manifest)
    target = RAW_DIR / "nypd_2022_2024.parquet"
    receipt = "_safestay_ingest.json"
    existing = target.exists()
    if existing:
        source = target / receipt
        if not source.is_file() or json.loads(source.read_text()) != manifest:
            raise FileExistsError(f"{target} already exists with different or unknown provenance. "
                                  "Keep that copy separately before rebuilding.")
    else:
        missing = next((path for path in paths if not path.is_file()), None)
        if missing:
            raise FileNotFoundError(f"Missing cached page {missing}. Rerun --fetch-only.")

    spark = (SparkSession.builder.master("local[2]").appName("SafeStay-T1-Raw")
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        with tempfile.TemporaryDirectory(dir=RAW_DIR) as tmp:
            stage = Path(tmp) / "raw.parquet"
            if not existing:
                record = T.StructType([T.StructField(c, T.StringType()) for c in NYPD_COLUMNS])
                wrapper = T.StructType([T.StructField("response", T.ArrayType(record))])
                envelopes = (spark.read.schema(wrapper).option("multiLine", True).option("mode", "FAILFAST")
                             .json([str(path) for path in paths]))
                raw = envelopes.select(F.explode("response").alias("complaint")).select("complaint.*")
                raw.write.parquet(str(stage))

            persisted = spark.read.parquet(str(target if existing else stage))
            n, first, last, months = persisted.agg(
                F.count("*"), F.min("cmplnt_fr_dt"), F.max("cmplnt_fr_dt"),
                F.countDistinct(F.substring("cmplnt_fr_dt", 1, 7))
            ).first()
            if persisted.columns != list(NYPD_COLUMNS) or n != manifest["expected_rows"]:
                raise ValueError(f"Raw Parquet failed schema or count check: {n:,} rows, "
                                 f"expected {manifest['expected_rows']:,}.")
            if not first or not last or months != 36 or first[:10] < "2022-01-01" or last[:10] >= "2025-01-01":
                raise ValueError(f"Invalid study-period coverage: {first} through {last}, {months} months.")
            if not existing:
                (stage / receipt).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
                stage.rename(target)
            print(f"RAW PASS | Parquet={n:,} | NYC={manifest['expected_rows']:,} | months={months}")
            print(f"Dates: {first} through {last}\nRaw Parquet: {target}")
    finally:
        spark.stop()


def download_all():
    build_parquet(collect_pages())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--test", action="store_true")
    mode.add_argument("--fetch-only", action="store_true")
    mode.add_argument("--from-cache", action="store_true")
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
    elif args.fetch_only:
        collect_pages()
    elif args.from_cache:
        manifest_file = RAW_DIR / "nypd_2022_2024_pages.json"
        if not manifest_file.is_file():
            ap.error("No three-year page list yet. Run --fetch-only first.")
        build_parquet(json.loads(manifest_file.read_text(encoding="utf-8")))
    else:
        download_all()
