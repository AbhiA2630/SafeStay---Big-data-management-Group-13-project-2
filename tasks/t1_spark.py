"""Task 1b: clean, classify and summarise with Spark. Owner: A.

Output: outputs/neighbourhood_month.parquet  (CONTRACT: see work-split doc)
        outputs/t1_summary.txt
Columns: precinct, precinct_name, year, month, total, persons, property, other, top3_offences
Run:    python -m tasks.t1_spark
"""
from pyspark.sql import SparkSession, functions as F, Window

from common.config import RAW_DIR, OUT_DIR, NYC_BBOX, PRECINCT_NAMES_CSV

# Document this mapping in the report (every ofns_desc value seen -> category).
# TODO(A): list distinct ofns_desc values first, then complete these sets.
PERSONS = {
    "ASSAULT 3 & RELATED OFFENSES", "FELONY ASSAULT", "ROBBERY", "RAPE", "SEX CRIMES",
    "MURDER & NON-NEGL. MANSLAUGHTER", "HARRASSMENT 2", "KIDNAPPING & RELATED OFFENSES",
}
PROPERTY = {
    "PETIT LARCENY", "GRAND LARCENY", "BURGLARY", "GRAND LARCENY OF MOTOR VEHICLE",
    "CRIMINAL MISCHIEF & RELATED OF", "THEFT-FRAUD", "POSSESSION OF STOLEN PROPERTY", "ARSON",
}


def main():
    spark = SparkSession.builder.appName("SafeStay-T1").master("local[*]") \
        .config("spark.driver.memory", "4g").getOrCreate()
    log = []

    df = spark.read.parquet(str(RAW_DIR / "nypd_2022_2024.parquet"))
    n = df.count(); log.append(("start", n))

    df = df.dropDuplicates(["cmplnt_num"])
    log.append(("drop duplicate cmplnt_num", df.count()))

    df = df.withColumn("date", F.to_date(F.substring("cmplnt_fr_dt", 1, 10))) \
           .filter(F.col("date").isNotNull())
    log.append(("drop rows without a date", df.count()))

    s, w, nth, e = NYC_BBOX
    df = (df.withColumn("lat", F.col("latitude").cast("double"))
            .withColumn("lon", F.col("longitude").cast("double"))
            .withColumn("precinct", F.col("addr_pct_cd").cast("int"))
            .filter(F.col("precinct").isNotNull() & F.col("lat").isNotNull() & F.col("lon").isNotNull()))
    log.append(("drop rows without precinct or coordinates", df.count()))

    df = df.filter(F.col("lat").between(s, nth) & F.col("lon").between(w, e))
    log.append(("keep points inside NYC bounding box", df.count()))
    # TODO(A, optional): also keep only points whose precinct_of() is not None (UDF with B's geo.py)

    df = df.withColumn("category",
        F.when(F.col("ofns_desc").isin(*PERSONS), "persons")
         .when(F.col("ofns_desc").isin(*PROPERTY), "property")
         .otherwise("other"))
    df = df.withColumn("year", F.year("date")).withColumn("month", F.month("date"))

    keys = ["precinct", "year", "month"]
    agg = df.groupBy(keys).agg(
        F.count("*").alias("total"),
        F.sum((F.col("category") == "persons").cast("int")).alias("persons"),
        F.sum((F.col("category") == "property").cast("int")).alias("property"),
        F.sum((F.col("category") == "other").cast("int")).alias("other"),
    )

    # top 3 offence types per precinct-month
    counts = df.groupBy(keys + ["ofns_desc"]).count()
    win = Window.partitionBy(*keys).orderBy(F.desc("count"), "ofns_desc")
    top3 = (counts.withColumn("r", F.row_number().over(win)).filter("r <= 3")
                  .groupBy(keys).agg(F.concat_ws("; ", F.collect_list("ofns_desc")).alias("top3_offences")))
    # TODO(A): collect_list order isn't guaranteed; sort by r before concatenating (array_sort on structs)

    names = spark.read.csv(str(PRECINCT_NAMES_CSV), header=True, inferSchema=True)
    result = agg.join(top3, keys, "left").join(names, "precinct", "left") \
                .orderBy("precinct", "year", "month")

    OUT_DIR.mkdir(exist_ok=True)
    result.toPandas().to_parquet(OUT_DIR / "neighbourhood_month.parquet", index=False)

    # t1_summary.txt
    lines, prev = [], None
    for step, count in log:
        removed = "" if prev is None else f"  (removed {prev - count:,})"
        lines.append(f"{step}: {count:,}{removed}")
        prev = count
    lines.append(f"precincts: {result.select('precinct').distinct().count()}")
    rng = df.agg(F.min("date"), F.max("date")).first()
    lines.append(f"date range: {rng[0]} to {rng[1]}")
    (OUT_DIR / "t1_summary.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    spark.stop()


if __name__ == "__main__":
    main()
