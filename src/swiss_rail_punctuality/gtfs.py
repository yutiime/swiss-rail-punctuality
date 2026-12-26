import os
import shutil
import tempfile
import zipfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb

from swiss_rail_punctuality.download import fetch

PERMALINK = "https://data.opentransportdata.swiss/dataset/timetable-{year}-gtfs2020/permalink"
STOPS_PATH = Path("data/gtfs/stops.txt")
MIN_STOPS = 90_000  # about 90% of the smallest timetable seen (101,324 stops in 2027)


def timetable_year(today: date) -> int:
    # the timetable changes on the Sunday after the second Saturday of December
    first = date(today.year, 12, 1)
    second_saturday = first + timedelta(days=(5 - first.weekday()) % 7 + 7)
    return today.year + 1 if today > second_saturday else today.year


def download_stops(year: int, dest: Path = STOPS_PATH) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile() as archive:
        with fetch(PERMALINK.format(year=year)) as resp:
            shutil.copyfileobj(resp, archive)
        with zipfile.ZipFile(archive) as z, z.open("stops.txt") as src, dest.open("wb") as out:
            shutil.copyfileobj(src, out)
    return dest


def load_stops(path: Path, conninfo: str) -> int:
    con = duckdb.connect()
    stops = f"read_csv('{path}', all_varchar = true)"
    n = con.sql(f"SELECT count(*) FROM {stops}").fetchone()[0]
    if n < MIN_STOPS:  # a truncated file would close every stop in the snapshot
        raise ValueError(f"{path}: {n:,} stops, expected at least {MIN_STOPS:,}")
        con.sql("INSTALL postgres; LOAD postgres")
    con.sql(f"ATTACH '{conninfo}' AS pg (TYPE postgres)")
    con.sql("CREATE SCHEMA IF NOT EXISTS pg.raw")
    con.sql(f"CREATE TABLE IF NOT EXISTS pg.raw.stops AS SELECT * FROM {stops} LIMIT 0")
    con.sql("BEGIN")
    con.sql("DELETE FROM pg.raw.stops")
    con.sql(f"INSERT INTO pg.raw.stops SELECT * FROM {stops}")
    con.sql("COMMIT")
    return n

if __name__ == "__main__":
    conninfo = (
        "host=swissrail-pg.postgres.database.azure.com port=5432 dbname=swissrail "
        f"user={os.environ.get('PGUSER', 'swissrail_admin')} sslmode=require"
    )
    path = download_stops(timetable_year(datetime.now(UTC).date()))
    print(f"{load_stops(path, conninfo):,} stops loaded", flush=True)