"""Build the NYC precinct-by-month Parquet and the cleaning audit. Run python -m tasks.t1_spark."""
import csv
import json
import os
import tempfile
from pathlib import Path

from pyspark.sql import SparkSession, Window, functions as F

from common.config import RAW_DIR, OUT_DIR, PRECINCT_NAMES_CSV
from common.geo import precinct_of
from tasks.t1_boundaries import city_boundaries

LOOKUP = Path(__file__).resolve().parents[1] / "data" / "offence_categories.csv"
CATEGORIES = ("persons", "property", "other")
KEYS = ["precinct", "year", "month"]


def read_lookup(path, key, value, convert=str):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        rows = [(convert(r[key]), r[value]) for r in csv.DictReader(f)]
    if not rows or len(dict(rows)) != len(rows) or any(v.strip() in ("", "TODO") for _, v in rows):
        raise ValueError(f"Incomplete or duplicate entries in {path}.")
    return dict(rows)


def offence_label():
    label = F.upper(F.trim("ofns_desc"))
    missing = label.isNull() | label.isin("", "(NULL)", "NULL", "N/A", "UNKNOWN")
    return F.when(missing, F.lit("(null)")).otherwise(label)


def clean(spark, raw, codes, bbox):
    typed = raw.select(
        F.trim("cmplnt_num").alias("id"),
        F.expr("try_cast(substr(cmplnt_fr_dt,1,10) AS date)").alias("date"),
        F.when(F.trim("addr_pct_cd").rlike(r"^[0-9]{1,3}([.]0+)?$"),
               F.expr("try_cast(addr_pct_cd AS double)").cast("int")).alias("precinct"),
        F.expr("try_cast(longitude AS double)").alias("lon"),
        F.expr("try_cast(latitude AS double)").alias("lat"),
        offence_label().alias("offence"))
    current = typed.persist()
    audit = [("Raw reports", current.count())]
    print(f"Raw reports: {audit[0][1]:,}", flush=True)

    def stage(label, next_frame):
        nonlocal current
        previous = current
        current = next_frame.persist()
        n = current.count()
        print(f"{label}: {n:,} ({audit[-1][1] - n:,} removed)", flush=True)
        audit.append((label, n))
        previous.unpersist()

    in_period = F.col("date").between("2022-01-01", "2024-12-31")
    valid_precinct = F.col("precinct").isin(list(codes))
    valid_coords = F.col("lon").between(-180, 180) & F.col("lat").between(-90, 90)
    west, south, east, north = bbox
    in_box = F.col("lon").between(west, east) & F.col("lat").between(south, north)
    stage("Present complaint ID", current.filter((F.length("id") > 0) &
                                                 ~F.upper("id").isin("(NULL)", "NULL")))
    ordering = [v.desc_nulls_last() for v in (in_period, valid_precinct, valid_coords, in_box)]
    ordering += [F.col(c).asc_nulls_last() for c in ("date", "precinct", "lon", "lat", "offence")]
    copies = Window.partitionBy("id").orderBy(*ordering)
    stage("Unique complaint ID", current.withColumn("_copy", F.row_number().over(copies))
          .filter(F.col("_copy") == 1).drop("_copy", "id"))
    stage("Present and parseable occurrence date", current.filter(F.col("date").isNotNull()))
    stage("Occurrence date in 2022–2024", current.filter(in_period))
    stage("Recognised reported precinct", current.filter(valid_precinct))
    stage("Valid geographic coordinates", current.filter(valid_coords))
    stage("Inside NYC bounding box", current.filter(in_box))

    # Materialise unique coordinates first, so repeated addresses do not rerun ray casting.
    points = current.select("lon", "lat").distinct().persist()
    print(f"Checking {points.count():,} distinct locations against the city's polygons...", flush=True)
    @F.udf("boolean")
    def inside_city(lon, lat):
        return precinct_of(lon, lat) is not None
    accepted = points.filter(inside_city("lon", "lat")).persist()
    print(f"Locations inside a precinct polygon: {accepted.count():,}", flush=True)
    stage("Inside NYC precinct polygons", current.join(accepted, ["lon", "lat"], "left_semi")
          .select("precinct", "date", "offence"))
    accepted.unpersist()
    points.unpersist()
    return current, audit


def aggregate(spark, clean_rows, names, mappings):
    lookup = spark.createDataFrame(list(mappings.items()), ["offence", "category"])
    rows = (clean_rows.join(F.broadcast(lookup), "offence", "left").fillna({"category": "other"})
            .withColumn("year", F.year("date")).withColumn("month", F.month("date")).persist())
    totals = rows.groupBy(*KEYS).agg(F.count("*").alias("total"), *[
        F.sum((F.col("category") == c).cast("long")).alias(c) for c in CATEGORIES])
    counts = rows.filter(F.col("offence") != "(null)").groupBy(*KEYS, "offence").count()
    order = Window.partitionBy(*KEYS).orderBy(F.desc("count"), F.asc("offence"))
    top = (counts.withColumn("r", F.row_number().over(order)).filter("r <= 3")
           .groupBy(*KEYS).agg(F.sort_array(F.collect_list(F.struct("r", "offence"))).alias("ranked"))
           .select(*KEYS, F.concat_ws("; ", F.col("ranked.offence")).alias("top3_offences")))

    name_table = spark.createDataFrame(list(names.items()), ["precinct", "precinct_name"])
    months = spark.createDataFrame([(y, m) for y in range(2022, 2025) for m in range(1, 13)], ["year", "month"])
    active = rows.select("precinct").distinct().join(F.broadcast(name_table), "precinct")
    panel = (active.crossJoin(F.broadcast(months)).join(totals, KEYS, "left").join(top, KEYS, "left")
             .fillna(0, ["total", *CATEGORIES]).fillna({"top3_offences": ""})
             .select("precinct", "precinct_name", "year", "month", "total", *CATEGORIES, "top3_offences")
             .orderBy(*KEYS).persist())
    return rows, panel


def main():
    names = read_lookup(PRECINCT_NAMES_CSV, "precinct", "precinct_name", int)
    mappings = read_lookup(LOOKUP, "ofns_desc", "category")
    if not set(mappings.values()) <= set(CATEGORIES):
        raise ValueError("Unexpected offence category in the lookup.")
    bbox, boundary_source = city_boundaries(names)
    root = Path(__file__).resolve().parents[1]
    worker_path = os.pathsep.join(p for p in (str(root), os.environ.get("PYTHONPATH")) if p)
    spark = (SparkSession.builder.master("local[2]").appName("SafeStay-T1")
             .config("spark.driver.memory", "2g").config("spark.sql.shuffle.partitions", "32")
             .config("spark.executorEnv.PYTHONPATH", worker_path)
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        raw_path = Path(RAW_DIR) / "nypd_2022_2024.parquet"
        manifest = json.loads((raw_path / "_safestay_ingest.json").read_text())
        raw = spark.read.parquet(str(raw_path))
        cleaned, audit = clean(spark, raw, names, bbox)
        if audit[0][1] != manifest["expected_rows"] or not audit[-1][1]:
            raise ValueError("Raw count must match the ingestion receipt and cleaned data must be nonempty.")
        rows, panel = aggregate(spark, cleaned, names, mappings)
        first, last, months = rows.agg(F.min("date"), F.max("date"), F.countDistinct("year", "month")).first()
        n, precincts, total, diff = panel.agg(
            F.count("*"), F.countDistinct("precinct"), F.sum("total"),
            F.sum(F.abs(F.col("total") - F.col("persons") - F.col("property") - F.col("other")))).first()
        if months != 36 or n != 36 * precincts or total != audit[-1][1] or diff != 0:
            raise ValueError("Monthly totals, category sums, or the 36-month panel failed reconciliation.")

        raw_hist = {r.offence: r["count"] for r in raw.select(offence_label().alias("offence"))
                    .groupBy("offence").count().collect()}
        kept_hist = {r.offence: r["count"] for r in rows.groupBy("offence").count().collect()}
        if sum(raw_hist.values()) != audit[0][1] or sum(kept_hist.values()) != total:
            raise ValueError("Offence counts failed reconciliation.")
        receipts = [page["received_at"] for page in manifest["pages"]]
        summary = ["NYPD Complaint Data Historic (qgea-i56i), by occurrence start date.",
                   f"Raw pages received (UTC) from {min(receipts)} through {max(receipts)}.",
                   f"Raw API count {manifest['expected_rows']:,} across {len(receipts)} data pages.",
                   f"NYC Department of City Planning police precincts (y76i-bdw7). {boundary_source}", "",
                   "| Cleaning stage | Reports remaining | Removed at this step |", "|---|---:|---:|"]
        previous = audit[0][1]
        for stage_name, count in audit:
            summary.append(f"| {stage_name} | {count:,} | {previous-count:,} |")
            previous = count
        summary += ["", f"Cleaned occurrence dates span {first} through {last}.",
                    f"The panel contains {n:,} rows, {precincts} observed precincts and {months} calendar months.",
                    f"Monthly totals and category totals both reconcile to {total:,} retained reports."]
        Path(OUT_DIR).mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=OUT_DIR) as tmp:
            staging = Path(tmp)
            panel.coalesce(1).write.parquet(str(staging / "parts"))
            part, = (staging / "parts").glob("part-*.parquet")
            (staging / "t1_summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
            with (staging / "t1_offence_mapping.csv").open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["ofns_desc", "category", "raw_reports", "retained_reports"])
                for label in sorted(raw_hist):
                    w.writerow([label, mappings.get(label, "other"), raw_hist[label], kept_hist.get(label, 0)])
            target = Path(OUT_DIR) / "neighbourhood_month.parquet"
            if target.is_dir():
                raise IsADirectoryError(f"Move the earlier Parquet directory {target} aside before writing a single file.")
            part.replace(target)
            for name in ("t1_summary.txt", "t1_offence_mapping.csv"):
                (staging / name).replace(Path(OUT_DIR) / name)
        print(f"T1 PASS | retained={total:,} | precincts={precincts} | panel_rows={n:,}", flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
