# Swiss Rail Punctuality

![CI](https://github.com/yutiime/swiss-rail-punctuality/actions/workflows/ci.yml/badge.svg)

Daily train punctuality in Switzerland, computed from the open delay data
on opentransportdata.swiss. The data is collected automatically every morning
in Azure, where the result is also recomputed.

## Result

93.37% of train arrivals were on time over 94 days (1 September to
3 December 2026, 13,092,918 arrivals). The daily job recomputes the
figure every morning; this page was last updated on 4 December 2026.

SBB reports 94.1% for 2025. I wouldn't expect the two numbers to match,
since they measure different things:

- SBB counts its own network. This dataset covers every Swiss operator.
- SBB weights by passengers carried. Here every stop counts the same.
- The periods differ.
- The measurement points differ.

The unweighted number is the one I wanted, because the Federal Office of
Transport has criticised passenger-weighted punctuality for hiding how
individual routes actually perform.

An arrival counts as on time if it is at most 3 minutes late.
Cancelled trains are left out.

## Reproduce

```bash
uv sync --group dbt
uv run python src/swiss_rail_punctuality/backfill.py 2026-10-20 2026-10-26
cd dbt
uv run --group dbt dbt build --select +fct_daily_punctuality
```

`backfill.py` collects a date range on your machine, and dbt computes the
result from whatever days are on disk, into the table `fct_daily_punctuality`
of `dbt/swiss_rail.duckdb`. The source only keeps about 50 days, so pick
recent dates. `metrics.py` computes the same figure in a single script and is
kept for the benchmark.

## How it works

```mermaid
flowchart LR
    src[("opentransportdata.swiss<br/>published ~03:12 UTC")]

    subgraph day["for each missing day"]
        direction LR
        dl["download.py<br/>fetch + header check"]
        tr["transform.py<br/>CSV → Parquet<br/>+ row-count check"]
        dl --> tr
    end

    job(["Azure Container Apps Job<br/>daily.py · 05:37 UTC"])
    me(["local<br/>backfill.py"])
    az[("Azure ADLS Gen2<br/>processed/")]
    pq[("data/processed")]
    m["dbt<br/>stg_arrivals → fct_daily_punctuality<br/>+ data tests"]
    res[/"results/punctuality.csv<br/>% on time per day"/]
    out[("dbt/swiss_rail.duckdb")]
    gtfs[("GTFS stops.txt<br/>downloaded by hand")]
    snap["dbt snapshot<br/>stops_snapshot (SCD2)"]

    src --> dl
    job -. runs .-> day
    me -. runs .-> day
    tr -- "daily: upload" --> az
    tr -- "backfill: keep" --> pq
    az --> m
    pq --> m
    m -- "in Azure" --> res
    m -- "local" --> out
    gtfs --> snap --> out

    classDef script fill:#1f6feb,stroke:#1f6feb,color:#ffffff
    classDef data fill:#f6f8fa,stroke:#8c959f,color:#24292f
    classDef ext fill:#fff8c5,stroke:#d4a72c,color:#24292f
    class dl,tr,m,job,me,snap script
    class pq,out,res,az data
    class src,gtfs ext
    style day fill:none,stroke:#8c959f,stroke-dasharray:5 5
```

Every day goes through the same steps: download the CSV, convert it to
Parquet, count its rows, and only then give the file its final name. A day
with far fewer rows than usual for its day of the week is rejected, so a bad
file is never mistaken for a finished one.

Two scripts drive these steps:

- `daily.py` runs every morning as an Azure Container Apps Job, from a Docker
  image that the CI builds and publishes on each push to `main`. It looks at
  the last 7 days, skips the ones already in Azure and uploads the rest, so a
  missed run is caught up the next morning. It then runs dbt, which rebuilds
  the punctuality from every day in storage, runs the data tests and writes
  `results/punctuality.csv`. A failing test fails the run.
- `backfill.py` is the manual tool: any date range, files kept on the local
  disk.

A day that fails does not stop the others, but the run still ends in error,
and Azure marks the execution as failed.

### Why Azure Container Apps Jobs

The source deletes its files after about 50 days, so collection cannot depend
on my macbook being on. The job first ran on a GitHub Actions schedule, whose
start time is not guaranteed. It now runs as an Azure Container Apps Job: the
container starts at 05:37 UTC, runs for under a minute and stops, which stays
within the monthly free grant. It reads and writes storage with a managed
identity, so there is no secret to store or renew. The files live in Azure
Blob Storage, which is also where the job checks what is already done.
GitHub Actions still runs the CI, builds the image and keeps a manual trigger
for `daily.py`.

### Why Parquet

One day of raw data is 608 MB as CSV and 43 MB as Parquet, about 14× smaller.
The types are stored too, so nothing gets re-parsed on every read. The CSV is
deleted after conversion, which keeps peak disk use to one CSV plus the
Parquet files accumulated so far.

### Why DuckDB

The metric is a single aggregation over a few columns, run occasionally.
There are no concurrent transactions, so a database server would be overkill.
DuckDB reads the Parquet files where they sit, with no server to run and no
data to load first. Aggregating 29 files (~71M rows) takes 0.1 s. 

### Why dbt

The punctuality used to be one SQL string inside `metrics.py`. dbt splits it
into a staging model, which renames the source's German columns and fixes
their types, and a mart, which holds the business rules: trains only, actual
times, cancellations left out, 3-minute threshold. The rules live in one
place, and the data tests (one row per day, known status values, on-time
never above total) run on every build: on my laptop, in the CI on small
fixtures, and every morning in Azure. dbt runs on DuckDB through dbt-duckdb,
so there is still no server. On 82 days, dbt and `metrics.py` give the same
result row for row.

### Stop history (SCD2)

dbt also keeps the history of the GTFS stops as a snapshot. Each build
compares the current `stops.txt` with the stored versions, closes the rows
that changed or disappeared and adds the new ones, with their validity dates.
Between the 2026 and 2027 timetables, it recorded 1,226 new stops, 7,760
removed and 292 renamed (see `docs/findings.md`).

## Known limits

- History starts on 1 September 2026. The source's CKAN API returns 403
  without a key, so the download reads the dataset's HTML page, which only
  lists recent days. Going further back would need the monthly archive.
- The figure above is updated by hand. The file the daily job writes in
  Azure (`results/punctuality.csv`) is always current.
- The stop history lives only in `dbt/swiss_rail.duckdb` on my laptop, which
  is neither versioned nor backed up. The snapshot does not run in Azure,
  because the job's database is thrown away after each run, and the GTFS file
  is downloaded by hand.
- Since the switch to dbt, `results/punctuality.csv` uses English column
  names (`service_date`, `total`, `on_time`, `percentage`).
- The row-count check only catches large losses, and weekday public holidays
  will trigger false alarms.
- The job's managed identity can delete blobs anywhere in the storage account,
  which is broader than the SAS token it replaced.
- The SAS token, still used by the local scripts and the manual GitHub
  workflow, expires on 26 January 2027 and has to be renewed by hand.
- The on-time threshold is the dbt variable `threshold_seconds`. Everything
  else is hardcoded.

## Documentation

- `docs/data_profile.md`: what the source contains, column by column
- `docs/decisions.md`: the choices made and why
- `docs/findings.md`: what the data shows beyond the headline figure
- `docs/benchmark.md`: the measurements quoted above