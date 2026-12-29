"""Run the SQL transformations and check their output."""

from .db import run_sql

# Each query returns the number of rows that break the rule.
CHECKS = {
    "readings use a unit other than µg/m³":
        "SELECT count(*) FROM raw_measurement WHERE units NOT IN ('µg/m³', 'ug/m3')",
    "station and hour are not unique":
        "SELECT count(*) - count(DISTINCT (location_id, local_hour)) FROM hourly",
    "an hour has both a value and an issue, or neither":
        "SELECT count(*) FROM hourly WHERE (pm25 IS NULL) = (issue IS NULL)",
    "hourly values fall outside 0-900":
        "SELECT count(*) FROM hourly WHERE pm25 NOT BETWEEN 0 AND 900",
    "a day has more than 24 hours":
        "SELECT count(*) FROM station_day WHERE valid_hours > 24",
    "measured data lies in the future":
        "SELECT count(*) FROM raw_measurement WHERE measured_at > now() + INTERVAL 1 HOUR",
    "a configured station has no raw data":
        "SELECT count(*) FROM dim_station WHERE location_id NOT IN "
        "(SELECT location_id FROM raw_measurement)",
    "a configured city has no model data":
        "SELECT count(*) FROM dim_city WHERE city NOT IN (SELECT city FROM model_day)",
}


def build(con) -> None:
    run_sql(con, "10_hourly.sql")
    run_sql(con, "20_daily.sql")


def check(con) -> list[str]:
    failures = []
    for rule, query in CHECKS.items():
        bad = con.execute(query).fetchall()[0][0]
        if bad:
            failures.append(f"{rule} ({bad} rows)")
    return failures
