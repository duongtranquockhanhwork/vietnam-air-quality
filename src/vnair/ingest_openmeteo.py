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


def start_time(key: str, chunk_hours: int) -> pd.Timestamp | None:
    """Files are either `year_2020.om` or `chunk_904.om` (counted from 1970)."""
    kind, number = re.search(r"/(year|chunk)_(\d+)\.om$", key).groups()
    if kind == "year":
        return pd.Timestamp(year=int(number), month=1, day=1, tz="UTC")
    return pd.Timestamp(int(number) * chunk_hours * 3600, unit="s", tz="UTC")


def grid_index(city: City, degrees: float) -> tuple[int, int]:
    """Row and column of the nearest cell; the grid starts at 90°S, 180°W."""
    return round((city.lat + 90) / degrees), round((city.lon + 180) / degrees)


def read_file(dataset: Dataset, variable: str, key: str, cities: list[City]) -> pd.DataFrame:
    filesystem = fsspec.filesystem("s3", anon=True)
    reader = OmFileReader.from_fsspec(filesystem, f"{BUCKET}/{key}")
    start = start_time(key, dataset.chunk_hours)
    parts = []
    for city in cities:
        row, col = grid_index(city, dataset.degrees)
        values = np.asarray(reader[row, col, slice(None)], dtype="float64").ravel()
        parts.append(pd.DataFrame({
            "dataset": dataset.name,
            "variable": variable,
            "city": city.name,
            "valid_at": pd.date_range(start, periods=len(values), freq="h"),
            "value": values,
            "source_key": key,
        }))
    return pd.concat(parts).dropna(subset=["value"])


def ingest(con, dataset: Dataset, cities: list[City]) -> int:
    # Adding or moving a city changes the signature, which reloads the files.
    signature = "-" + hashlib.sha1(repr(cities).encode()).hexdigest()[:8]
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

    with ThreadPoolExecutor(WORKERS) as pool:
        frames = pool.map(lambda job: read_file(dataset, job[0], job[1].key, cities), jobs)
        for (_, obj), frame in zip(jobs, frames, strict=True):
            db.replace_files(con, "raw_grid", frame, [obj], signature)
    return len(jobs)
