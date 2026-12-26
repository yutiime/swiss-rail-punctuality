import io
import zipfile
from datetime import date

import pytest

from swiss_rail_punctuality import gtfs


def test_timetable_year_switches_on_the_december_change():
    assert gtfs.timetable_year(date(2026, 12, 12)) == 2026  # last day of the 2026 timetable
    assert gtfs.timetable_year(date(2026, 12, 13)) == 2027  # change day
    assert gtfs.timetable_year(date(2027, 6, 1)) == 2027
    assert gtfs.timetable_year(date(2025, 12, 14)) == 2026


def test_download_stops_extracts_only_stops(tmp_path, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("stops.txt", "stop_id,stop_name\n1,A\n")
        z.writestr("trips.txt", "big")
    buf.seek(0)
    asked = []

    def fake_fetch(url):
        asked.append(url)
        return buf

    monkeypatch.setattr(gtfs, "fetch", fake_fetch)
    out = gtfs.download_stops(2027, tmp_path / "stops.txt")
    assert out.read_text() == "stop_id,stop_name\n1,A\n"
    assert asked == [gtfs.PERMALINK.format(year=2027)]


def test_load_stops_rejects_a_truncated_file(tmp_path):
    path = tmp_path / "stops.txt"
    path.write_text("stop_id,stop_name\n1,A\n")
    with pytest.raises(ValueError, match="expected at least"):
        gtfs.load_stops(path, "host=unused")