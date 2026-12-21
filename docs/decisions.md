# Decisions

## Downloading through the dataset page
- Choice: the script reads the dataset's HTML page to find the file link for each day.
- Reason: the official API (CKAN) rejects requests without an access key (403).
- Limitation: the page lists only recent days. Historical data will require the monthly archive. If the page structure changes, switch to an API key.



## Deleting the CSV after conversion
- Choice: once a day is converted to Parquet and has passed the row-count check, its CSV is deleted.
- Reason: one day is 608 MB as CSV and 43 MB as Parquet. Keeping the CSVs would fill my laptop's disk and the CI runner's within weeks.
- Limitation: reprocessing a day from the raw file means downloading it again, which is only possible while the source still keeps it (about 50 days).



## Reading only finished Parquet files
- Choice: `metrics.py` reads `*.parquet`, never `*.parquet.part`.
- Reason: a `.part` file is a day still being written or rejected by the row-count check. The glob leaves it out, so a half-written day never enters the result.



## Comparison with the official SBB figure

My result: 93.56% (September 2026, 3-minute threshold, all rail operators)
SBB's 2025 figure: 94.1% (passenger services, 3-minute threshold) — source: <https://reporting.sbb.ch/fr/ponctualite?=&years=1,4,5,6,7&scroll=0&highlighted=>

The 0.5 percentage-point difference can be explained by four methodological differences:

| Difference | Likely effect |
| --- | --- |
| Scope: all operators in my dataset, SBB only in theirs | pulls my figure down |
| Period: one month versus a full year | could shift the result either way |
| SBB also publishes punctuality weighted by passenger numbers | different methodology from mine |
| Measurement points: all stops in my dataset, scope unknown in theirs | uncertain effect |



## Daily collection on GitHub Actions (replaced, see below)
- Choice: a scheduled GitHub Actions workflow runs `daily.py` every day at 05:37 UTC.
- Reason: the source keeps only about 50 days, so collection must not depend on my laptop being on. A single short daily job does not justify an orchestrator such as Airflow; GitHub Actions is free for public repositories and already runs the CI.
- Timing: files are published around 03:12 UTC. 05:37 leaves a margin and avoids the top of the hour, when scheduled runs queue up.
- Limitation: start times are not guaranteed, and scheduled workflows are disabled after 60 days without activity on the repository.



## 7-day catch-up window
- Choice: each run looks at the last 7 days and processes only the ones missing from storage.
- Reason: a failed or skipped run is repaired by the following ones without manual action. Checking a day that is already stored costs a single request.
- Limitation: a day that keeps failing is retried, and reported, every morning for a week.



## Azure Blob Storage as the reference
- Choice: daily Parquet files go to an ADLS Gen2 container in Switzerland North, with LRS redundancy and 7-day soft delete.
- Reason: the GitHub machine is wiped after each run, so the files must live elsewhere, and the "already done?" check looks at storage instead of the local disk. ADLS Gen2 is the storage Databricks will read from later.
- Uploads never overwrite an existing file.
- Limitation: LRS keeps three copies in one datacentre. For days older than the source's retention, storage and my laptop hold the only copies.



## SAS token with least privilege
- Choice: the job authenticates with a SAS token limited to the `processed` container: read, create, write and list, no delete, HTTPS only, 3-month expiry.
- Reason: if it leaks, it cannot delete data and stops working on its own.
- Since December 2026 the Azure job uses a managed identity instead (see below). The token is still used by the local scripts and the manual GitHub workflow.
- Expiry: 26-01-2027. Renew the token and update the GitHub secret before then.



## Row-count check before publishing
- Choice: each day is written to a `.part` file, its row count is checked against a floor for its day type, and only then is it renamed (write-audit-publish).
- Floors: 2,000,000 rows on weekdays, 1,700,000 on Saturdays, 1,300,000 on Sundays, about 80% of the lowest day observed in September–October 2026.
- Reason: a bad day never gets its final name, so it can never be mistaken for a finished day.
- Limitation: only large losses are caught (a 3% truncation would pass), and weekday public holidays will trigger false alarms.



## Docker image built by the CI
- Choice: a Dockerfile on uv's Python 3.13 Debian slim image. On each push to `main`, after the tests pass, the CI builds the image and pushes it to GitHub Container Registry as `:latest` and as the commit SHA.
- Reason: the same code and dependencies run on my laptop and in Azure. The package is public because the image contains no secrets.
- Limitation: the job pulls `:latest`, so whatever passes the CI reaches the next scheduled run.



## Daily job on Azure Container Apps Jobs
- Choice: `daily.py` runs as a scheduled Container Apps Job in Switzerland North (Consumption profile, 1 vCPU, 2 GiB, cron `37 5 * * *` UTC, 1800 s timeout, no retry). The GitHub schedule was removed after two scheduled Azure runs succeeded; `workflow_dispatch` is kept for manual runs.
- Reason: practise running a container in Azure, and start times are respected. Runs last under a minute, well within the monthly free grant.
- Logs go to a Log Analytics workspace (`swissrail-logs`).



## Managed identity instead of the SAS token
- Choice: the job has a system-assigned identity with the Storage Blob Data Contributor role on the storage account. `storage.py` uses the SAS token when `AZURE_SAS_TOKEN` is set, and `DefaultAzureCredential` otherwise.
- Reason: no secret to store, leak or renew.
- Limitation: the role allows deletes on the whole account, while the SAS token was limited to one container without delete. Scoping the role to the containers would restore that.



## Punctuality computed in Azure (replaced by dbt, see below)
- Choice: after the uploads, the job runs the same SQL with DuckDB's Azure extension, reading `az://processed/*.parquet` and writing `az://results/punctuality.csv`.
- Reason: the result is computed where the data lives, without copying it to a laptop.
- Detail: DuckDB's default HTTP transport could not find the CA certificates in the Debian image. `SET azure_transport_option_type = 'curl'` fixes it.
- Limitation: everything is recomputed every day, which is fine at this volume. This path only works inside Azure, because the extension does not accept SAS tokens.



## Alert on failed executions
- Choice: a metric alert on Job Executions with State = Failed, Maximum > 0, checked every 5 minutes over 15 minutes, emailing me through an action group (about $0.10 a month).
- Status: not validated. In a test on 26 November 2026 the metric recorded the failure, but the rule did not fire.



## dbt for the transformations
- Choice: the punctuality is computed by a dbt project (`dbt/`) running on DuckDB through dbt-duckdb: a staging model `stg_arrivals` (English names, types) and a mart `fct_daily_punctuality` (business rules and aggregation), with data tests.
- Reason: the on-time rules are written once, tested on every build and documented with lineage. 
- Check: on 82 days, the dbt model and `metrics.py` give identical rows.
- `metrics.py` stays for the benchmark.



## dbt in the daily job
- Choice: after the uploads, `daily.py` runs `dbt build --select +fct_daily_punctuality --target azure`. The `azure` target reads `az://processed/*.parquet` with the managed identity and the `curl` transport, and a post-hook, active only on that target, copies the table to `az://results/punctuality.csv`.
- Reason: a single definition of the metric, from local runs to production, and the data tests run every morning: a test failure fails the job.
- Limitation: the image is larger (344 MB compressed) and the tests on `stg_arrivals` read all the Parquet files again, so a run takes longer than before.



## Separate CI target and fixtures
- Choice: source paths come from the `ARRIVALS_PATH` and `STOPS_PATH` environment variables, with the local paths as defaults. The CI runs `dbt build --target ci` on `tests/fixtures/sample.parquet` and `tests/fixtures/stops.txt`, into a throwaway `ci.duckdb`.
- Reason: the CI has no access to the real data, and a build on fixtures against the local database would close every stop of the snapshot.



## GTFS stops snapshot (SCD2)
- Choice: a dbt snapshot `stops_snapshot` on `stg_stops`, keyed on `stop_id`, check strategy on name, coordinates, type, parent station and platform, `hard_deletes: invalidate`.
- Reason: keep every version of a stop with its validity dates instead of overwriting it.
- First result: the 2026 and 2027 timetable files of 10 December 2026 gave 1,226 new stops, 7,760 removed and 292 renamed, and no coordinate changes.
- Limitation: the history lives only in the local `swiss_rail.duckdb`. The snapshot cannot run in the Azure job, whose database is thrown away after each run. The validity dates are the times the snapshot ran, not the publication dates of the files. 
