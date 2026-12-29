import gzip

import pandas as pd
import pytest

from vnair import db, s3
from vnair.config import City, load_sources
from vnair.ingest_openaq import parse_file, to_frame
from vnair.ingest_openmeteo import grid_index, start_time

HEADER = '"location_id","sensors_id","location","datetime","lat","lon",'
HEADER += '"parameter","units","value"\n'
ROW = '1,9,"Park, Main street-1","2025-01-20T01:00:00+07:00","21.0","105.8","{}","µg/m³","{}"\n'


def archive_file(*rows):
    return gzip.compress((HEADER + "".join(ROW.format(*row) for row in rows)).encode())


def load(con, key, etag, *rows):
    frame = to_frame(parse_file(archive_file(*rows), key))
    db.replace_files(con, "raw_measurement", frame, [s3.S3Object(key, etag, 1)])


def stored(con):
    return con.execute("SELECT value FROM raw_measurement ORDER BY value").fetchall()


def test_parser_handles_commas_and_keeps_only_pm25():
    [row] = parse_file(archive_file(("pm25", "12.5"), ("no2", "40")), "key")
    assert row[1] == "Park, Main street-1"
    assert row[6] == 12.5


def test_unchanged_files_are_skipped_and_changed_files_replaced(con):
    load(con, "a", "v1", ("pm25", "10"))
    load(con, "b", "v1", ("pm25", "50"))
    listing = [s3.S3Object("a", "v2", 1), s3.S3Object("b", "v1", 1), s3.S3Object("c", "v1", 1)]
    assert [o.key for o in db.pending(con, listing)] == ["a", "c"]

    load(con, "a", "v2", ("pm25", "11"))
    assert stored(con) == [(11,), (50,)]


def test_file_without_pm25_is_still_marked_as_loaded(con):
    load(con, "a", "v1", ("no2", "10"))
    assert stored(con) == []
    assert db.pending(con, [s3.S3Object("a", "v1", 1)]) == []


def test_failed_load_leaves_the_old_data(con):
    load(con, "a", "v1", ("pm25", "10"))
    with pytest.raises(Exception, match="nonsense"):
        db.replace_files(
            con, "raw_measurement", pd.DataFrame({"nonsense": [1]}), [s3.S3Object("a", "v2", 1)]
        )
    assert stored(con) == [(10,)]
    assert len(db.pending(con, [s3.S3Object("a", "v2", 1)])) == 1


def test_changed_city_list_forces_a_reload(con):
    listing = [s3.S3Object("grid", "v1", 1)]
    db.replace_files(con, "raw_grid", pd.DataFrame(), listing, "-cities1")
    assert db.pending(con, listing, "-cities1") == []
    assert db.pending(con, listing, "-cities2") == listing


def test_listing_is_paginated(monkeypatch):
    page = (
        '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Contents>'
        '<Key>{}</Key><ETag>"e"</ETag><Size>5</Size></Contents>{}</ListBucketResult>'
    )

    def fake_get(url, params):
        if "continuation-token" in params:
            assert params["continuation-token"] == "next+page"
            return page.format("second", "").encode()
        more = "<NextContinuationToken>next+page</NextContinuationToken>"
        return page.format("first", more).encode()

    monkeypatch.setattr(s3, "_get", fake_get)
    assert [o.key for o in s3.list_objects("bucket", "x/")] == ["first", "second"]


def test_file_names_map_to_start_times():
    assert start_time("data/x/year_2020.om", 504) == pd.Timestamp("2020-01-01", tz="UTC")
    assert start_time("data/x/chunk_2.om", 24) == pd.Timestamp("1970-01-03", tz="UTC")


def test_grid_index_is_the_nearest_cell():
    row, col = grid_index(City("Hanoi", 21.03, 105.85), 0.4)
    assert abs(row * 0.4 - 90 - 21.03) <= 0.2
    assert abs(col * 0.4 - 180 - 105.85) <= 0.2


def test_shipped_config_is_valid():
    assert len(load_sources().stations) > 30
