"""Load measured PM2.5 from the OpenAQ archive on AWS.

The archive holds one gzipped CSV per station per day, released 72 hours after the day ends.
"""

import csv
import gzip
import io
import logging
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import db, s3
from .config import Station

BUCKET = "openaq-data-archive"
COLUMNS = [
    "location_id", "location_name", "measured_at", "lat", "lon", "units", "value", "source_key",
]
BATCH_SIZE = 1000
WORKERS = 32
log = logging.getLogger(__name__)


def parse_file(content: bytes, source_key: str) -> list[tuple]:
    """Read one archive file and keep the PM2.5 rows.

    Columns are read by name with a real CSV parser: station names can contain commas.
    """
    text = gzip.decompress(content).decode("utf-8")
    return [
        (
            int(row["location_id"]), row["location"], row["datetime"], float(row["lat"]),
            float(row["lon"]), row["units"], float(row["value"]), source_key,
        )
        for row in csv.DictReader(io.StringIO(text))
        if row["parameter"] == "pm25" and row["value"]
    ]


def to_frame(rows: list[tuple]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=COLUMNS)
    frame["measured_at"] = pd.to_datetime(frame["measured_at"], utc=True)
    return frame


def ingest(con, stations: list[Station]) -> int:
    def list_station(station: Station) -> list[s3.S3Object]:
        return list(s3.list_objects(BUCKET, f"records/csv.gz/locationid={station.id}/"))

    with ThreadPoolExecutor(WORKERS) as pool:
        listed = [obj for objects in pool.map(list_station, stations) for obj in objects]
        todo = db.pending(con, listed)
        log.info("OpenAQ: %d files in the archive, %d to load", len(listed), len(todo))
        for start in range(0, len(todo), BATCH_SIZE):
            batch = todo[start : start + BATCH_SIZE]
            contents = pool.map(lambda o: s3.fetch(BUCKET, o.key), batch)
            rows = [
                row
                for obj, content in zip(batch, contents, strict=True)
                for row in parse_file(content, obj.key)
            ]
            db.replace_files(con, "raw_measurement", to_frame(rows), batch)
            log.info("OpenAQ: loaded %d files, %d readings", len(batch), len(rows))
    return len(todo)
