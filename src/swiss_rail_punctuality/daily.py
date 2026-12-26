import os
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta

from swiss_rail_punctuality import gtfs, storage
from swiss_rail_punctuality.download import download_day
from swiss_rail_punctuality.transform import to_parquet

DAYS_BACK = 7 # a missed or failed run is caught up by the next ones 

def daily(today:date) -> list[tuple[str, Exception]]: 
    failed = [] 
    for n in range(DAYS_BACK, 0, -1): 
        d = (today - timedelta(days=n)).isoformat() 
        if storage.exists(d): 
            continue 
        try: 
            csv_path = download_day(d) 
            storage.upload(to_parquet(d)) 
            csv_path.unlink() 
            print(f"{d}: uploaded", flush=True) 
        except Exception as e: # noqa: BLE001 - one bad day must block the others
            failed.append((d, e)) 
            print(f"{d}: FAILED {e}", flush=True) 
    print(f"checked {DAYS_BACK} days, {len(failed)} failed", flush=True)
    return failed 

if __name__ == "__main__":
    today = datetime.now(UTC).date()
    failed = daily(today)
    dbt = ["dbt", "build", "--project-dir", "dbt", "--profiles-dir", "dbt"]
    subprocess.run(
        [*dbt, "--select", "+fct_daily_punctuality", "--target", "azure"],
        check=True,
        env={**os.environ, "ARRIVALS_PATH": "az://processed/*.parquet"},
    )
    stops = gtfs.download_stops(gtfs.timetable_year(today))
    print(f"{gtfs.load_stops(stops, gtfs.CONNINFO):,} stops loaded", flush=True)
    subprocess.run([*dbt, "--select", "stg_stops+", "--target", "pg"], check=True)
    if failed:
        sys.exit(1) 