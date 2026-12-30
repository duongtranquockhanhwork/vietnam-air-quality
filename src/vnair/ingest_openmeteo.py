"""Load model data (CAMS air quality, ERA5 weather) from Open-Meteo's open data on AWS.

Each .om file is a compressed global cube of (latitude, longitude, time). Only the blocks
that contain the configured cities are downloaded, not the whole file.
"""

import hashlib
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import fsspec
import numpy as np
import pandas as pd
from omfiles import OmFileReader

from . import db, s3
from .config import City

BUCKET = "openmeteo"
WORKERS = 8
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Dataset:
    name: str
    variables: tuple[str, ...]
    chunk_hours: int
    degrees: float
    first_year: int  # ignore older data


CAMS = Dataset("cams_global", ("pm2_5",), 217, 0.4, 2025)
ERA5 = Dataset(
    "copernicus_era5",
    ("temperature_2m", "dew_point_2m", "precipitation", "wind_u_component_10m",
     "wind_v_component_10m"),
    504, 0.25, 2016,
)


def start_time(key: str, chunk_hours: int) -> pd.Timestamp:
    """Files are either `year_2020.om` or `chunk_904.om` (counted from 1970)."""
    kind, number = re.search(r"/(year|chunk)_(\d+)\.om$", key).groups()
    if kind == "year":
        return pd.Timestamp(year=int(number), month=1, day=1, tz="UTC")
    return pd.Timestamp(int(number) * chunk_hours * 3600, unit="s", tz="UTC")


def run_time(key: str) -> pd.Timestamp | None:
    """Start of a CAMS run, or None for files that are not needed.

    Only the 12:00 UTC runs are used: they are the newest ones available in the Vietnamese
    morning, when the daily update runs.
    """
    match = re.search(r"/(\d{4})/(\d{2})/(\d{2})/1200Z/pm2_5\.om$", key)
    return pd.Timestamp("-".join(match.groups()) + " 12:00", tz="UTC") if match else None


def grid_index(city: City, degrees: float) -> tuple[int, int]:
    """Row and column of the nearest cell; the grid starts at 90°S, 180°W."""
    return round((city.lat + 90) / degrees), round((city.lon + 180) / degrees)


def cities_signature(cities: list[City]) -> str:
    """Adding or moving a city changes the signature, which reloads the files."""
    points = [(c.name, c.lat, c.lon) for c in cities]
    return "-" + hashlib.sha1(repr(points).encode()).hexdigest()[:8]


def read_cities(
    key: str, start: pd.Timestamp, degrees: float, cities: list[City]
) -> pd.DataFrame:
    """Hourly values at each city, read from one file that begins at `start`."""
    filesystem = fsspec.filesystem("s3", anon=True)
    reader = OmFileReader.from_fsspec(filesystem, f"{BUCKET}/{key}")
    parts = []
    for city in cities:
        row, col = grid_index(city, degrees)
        values = np.asarray(reader[row, col, slice(None)], dtype="float64").ravel()
        parts.append(pd.DataFrame({
            "city": city.name,
            "valid_at": pd.date_range(start, periods=len(values), freq="h"),
            "value": values,
            "source_key": key,
        }))
    return pd.concat(parts).dropna(subset=["value"])


def ingest(con, dataset: Dataset, cities: list[City]) -> int:
    """Load the merged series: for each hour, the value from the newest run that covers it."""
    signature = cities_signature(cities)
    first = pd.Timestamp(year=dataset.first_year, month=1, day=1, tz="UTC")
    jobs = []
    for variable in dataset.variables:
        objects = [
            o
            for o in s3.list_objects(BUCKET, f"data/{dataset.name}/{variable}/")
            if start_time(o.key, dataset.chunk_hours) >= first - pd.Timedelta(days=31)
        ]
        jobs += [(variable, o) for o in db.pending(con, objects, signature)]
    log.info("%s: %d files to read", dataset.name, len(jobs))

    def read(job: tuple[str, s3.S3Object]) -> pd.DataFrame:
        variable, obj = job
        start = start_time(obj.key, dataset.chunk_hours)
        frame = read_cities(obj.key, start, dataset.degrees, cities)
        return frame.assign(dataset=dataset.name, variable=variable)

    with ThreadPoolExecutor(WORKERS) as pool:
        for (_, obj), frame in zip(jobs, pool.map(read, jobs), strict=True):
            db.replace_files(con, "raw_grid", frame, [obj], signature)
    return len(jobs)


def ingest_runs(con, cities: list[City]) -> int:
    """Load CAMS forecasts as they were issued, one file per run.

    The bucket keeps about three months of runs, so the warehouse slowly collects a longer
    record than can be downloaded.
    """
    signature = cities_signature(cities)
    objects = [o for o in s3.list_objects(BUCKET, "data_run/cams_global/") if run_time(o.key)]
    todo = db.pending(con, objects, signature)
    log.info("CAMS runs: %d in the archive, %d to read", len(objects), len(todo))

    def read(obj: s3.S3Object) -> pd.DataFrame:
        start = run_time(obj.key)
        return read_cities(obj.key, start, CAMS.degrees, cities).assign(run_at=start)

    with ThreadPoolExecutor(WORKERS) as pool:
        for obj, frame in zip(todo, pool.map(read, todo), strict=True):
            db.replace_files(con, "raw_forecast", frame, [obj], signature)
    return len(todo)
