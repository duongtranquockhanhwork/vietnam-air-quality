"""Command line entry point: `vnair ingest | transform | forecast | export | run`."""

import argparse
import logging
import sys

from . import db, export, forecast, ingest_openaq, ingest_openmeteo, transform
from .config import load_sources


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vnair", description=__doc__)
    parser.add_argument("step", choices=["ingest", "transform", "forecast", "export", "run"])
    step = parser.parse_args(argv).step
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    sources = load_sources()
    con = db.connect()
    db.load_dimensions(con, sources)

    if step in ("ingest", "run"):
        ingest_openaq.ingest(con, sources.stations)
        ingest_openmeteo.ingest(con, ingest_openmeteo.CAMS, sources.cities)
        # Weather is only used by the forecast, which covers the two cities with long records.
        long_record = [c for c in sources.cities if c.name in forecast.REFERENCE_STATIONS]
        ingest_openmeteo.ingest(con, ingest_openmeteo.ERA5, long_record)
    if step in ("transform", "run"):
        transform.build(con)
        failures = transform.check(con)
        for failure in failures:
            logging.error("Data check failed: %s", failure)
        if failures:
            return 1
    if step in ("forecast", "run"):
        forecast.run(con)
    if step in ("export", "run"):
        export.run(con)
    return 0


if __name__ == "__main__":
    sys.exit(main())
