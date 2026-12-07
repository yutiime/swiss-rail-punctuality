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
uv sync
uv run python src/swiss_rail_punctuality/backfill.py 2026-10-20 2026-10-26
uv run python src/swiss_rail_punctuality/metrics.py
```

`backfill.py` collects a date range on your machine, and `metrics.py` computes
the result from whatever days are on disk. It is written to
`output/punctuality.csv`. The source only keeps about 50 days, so pick recent
dates.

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
    m["metrics.py<br/>DuckDB SQL"]
    res[/"results/punctuality.csv<br/>% on time per day"/]
    out[/"output/punctuality.csv"/]

    src --> dl
    job -. runs .-> day
    me -. runs .-> day
    tr -- "daily: upload" --> az
    tr -- "backfill: keep" --> pq
    az --> m
    pq --> m
    m -- "in Azure" --> res
    m -- "local" --> out

    classDef script fill:#1f6feb,stroke:#1f6feb,color:#ffffff
    classDef data fill:#f6f8fa,stroke:#8c959f,color:#24292f
    classDef ext fill:#fff8c5,stroke:#d4a72c,color:#24292f
    class dl,tr,m,job,me script
    class pq,out,res,az data
    class src ext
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
  missed run is caught up the next morning. It then recomputes the punctuality
  from every day in storage and writes it to `results/punctuality.csv`.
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

## Known limits

- History starts on 1 September 2026. The source's CKAN API returns 403
  without a key, so the download reads the dataset's HTML page, which only
  lists recent days. Going further back would need the monthly archive.
- The figure above is updated by hand. The file the daily job writes in
  Azure (`results/punctuality.csv`) is always current.
- The row-count check only catches large losses, and weekday public holidays
  will trigger false alarms.
- The job's managed identity can delete blobs anywhere in the storage account,
  which is broader than the SAS token it replaced.
- The SAS token, still used by the local scripts and the manual GitHub
  workflow, expires on 26 January 2027 and has to be renewed by hand.
- The on-time threshold and the output paths are parameters of
  `punctuality()`. Everything else is hardcoded.

## Documentation

- `docs/data_profile.md`: what the source contains, column by column
- `docs/decisions.md`: the choices made and why
- `docs/findings.md`: what the data shows beyond the headline figure
- `docs/benchmark.md`: the measurements quoted above