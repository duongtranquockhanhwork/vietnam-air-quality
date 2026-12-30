"""DuckDB connection, raw tables and the ingestion manifest."""

from importlib import resources
from pathlib import Path

import duckdb

from .config import DB_PATH, TIMEZONE, Sources
from .s3 import S3Object


def connect(path: Path | str = DB_PATH) -> duckdb.DuckDBPyConnection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute(f"SET TimeZone = '{TIMEZONE}'")
    run_sql(con, "00_raw.sql")
    return con


def run_sql(con: duckdb.DuckDBPyConnection, name: str) -> None:
    con.execute(resources.files("vnair").joinpath("sql", name).read_text(encoding="utf-8"))


def load_dimensions(con: duckdb.DuckDBPyConnection, sources: Sources) -> None:
    """Replace the station and city tables with what the config file says."""
    con.execute("BEGIN")
    con.execute(
        "CREATE OR REPLACE TABLE dim_station (location_id INTEGER, name VARCHAR, name_vi VARCHAR, "
        "city VARCHAR, kind VARCHAR, valid_from DATE)"
    )
    con.execute("CREATE OR REPLACE TABLE dim_city (city VARCHAR, name_vi VARCHAR)")
    con.executemany(
        "INSERT INTO dim_station VALUES (?, ?, ?, ?, ?, ?)",
        [[s.id, s.name, s.name_vi, s.city, s.kind, s.valid_from] for s in sources.stations],
    )
    con.executemany(
        "INSERT INTO dim_city VALUES (?, ?)", [[c.name, c.name_vi] for c in sources.cities]
    )
    con.execute("COMMIT")


def pending(
    con: duckdb.DuckDBPyConnection, objects: list[S3Object], signature: str = ""
) -> list[S3Object]:
    """Objects that are new or changed since the last run.

    The ETag changes when a publisher patches a file, so late corrections are picked up
    without reloading everything. `signature` covers settings that affect what is read
    from a file (such as the list of cities): changing them forces a reload.
    """
    seen = dict(con.execute("SELECT source_key, version FROM raw_file").fetchall())
    return [o for o in objects if seen.get(o.key) != o.etag + signature]


def replace_files(
    con: duckdb.DuckDBPyConnection,
    table: str,
    frame,
    objects: list[S3Object],
    signature: str = "",
) -> None:
    """Load a batch atomically: old rows out, new rows in, manifest updated, or nothing."""
    keys = [o.key for o in objects]
    con.execute("BEGIN")
    try:
        con.execute(f"DELETE FROM {table} WHERE source_key IN (SELECT unnest(?))", [keys])
        con.execute("DELETE FROM raw_file WHERE source_key IN (SELECT unnest(?))", [keys])
        if len(frame):
            con.register("batch", frame)
            con.execute(f"INSERT INTO {table} BY NAME SELECT * FROM batch")
            con.unregister("batch")
        con.execute(
            "INSERT INTO raw_file SELECT unnest(?), unnest(?), now()",
            [keys, [o.etag + signature for o in objects]],
        )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
