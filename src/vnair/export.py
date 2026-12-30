"""Write the dashboard data and the summary behind the README."""

import json

import pandas as pd

from . import reports
from .config import DASHBOARD_DATA, TIMEZONE
from .db import run_sql

# Results that both the README and the page use.
SUMMARY = {
    "years": "SELECT city, source, year, pm25, days FROM report_year ORDER BY ALL",
    "season": "SELECT city, month, pm25, years FROM report_season ORDER BY ALL",
    "hours": "SELECT city, season, hour, round(pm25, 1) AS pm25 FROM report_hour ORDER BY ALL",
    "exceed": "SELECT * FROM report_exceed ORDER BY ALL",
    "model": "SELECT * FROM report_model ORDER BY ALL",
    "city_model": "SELECT * FROM report_city_model ORDER BY pm25 DESC",
    "agreement": "SELECT * FROM report_agreement ORDER BY ALL",
    "cleaning": "SELECT * FROM report_cleaning ORDER BY ALL",
    "issues": """
        SELECT coalesce(issue, 'valid') AS issue, count(*) AS hours
        FROM hourly GROUP BY ALL ORDER BY hours DESC""",
    "stations": """
        SELECT location_id AS id, name, city, kind, first_day, last_day, valid_days, usable,
               shared_days, difference
        FROM station_coverage LEFT JOIN report_station USING (location_id)
        ORDER BY city, kind DESC, valid_days DESC""",
}

# Larger tables that only the page uses.
PAGE = {
    "names": """
        SELECT name, name_vi FROM dim_station UNION SELECT city, name_vi FROM dim_city
        ORDER BY ALL""",
    # A start date and one value per day. Days without data stay in the list as null.
    "series": """
        WITH values_by_day AS (
            SELECT city, source, day, pm25, stations FROM city_day
            UNION ALL
            SELECT city, 'model', day, pm25, NULL FROM model_day
            WHERE city IN (SELECT city FROM dim_station)
        ),
        calendar AS (
            SELECT city, source, CAST(unnest(every_day) AS DATE) AS day
            FROM (
                SELECT city, source,
                       generate_series(min(day), max(day), INTERVAL 1 DAY) AS every_day
                FROM values_by_day GROUP BY ALL
            )
        )
        SELECT city, source, min(day) AS start, list(round(pm25, 1) ORDER BY day) AS pm25,
               list(stations ORDER BY day) FILTER (source = 'local') AS stations
        FROM calendar LEFT JOIN values_by_day USING (city, source, day)
        GROUP BY ALL ORDER BY ALL""",
    "months": """
        SELECT city, source, year, month, round(pm25, 1) AS pm25, days
        FROM report_month ORDER BY ALL""",
    "positions": """
        SELECT location_id AS id, lat, lon FROM station_coverage ORDER BY id""",
    "station_months": """
        SELECT location_id AS id, min(month) AS start,
               list(CAST(days AS INTEGER) ORDER BY month) AS days
        FROM (
            SELECT location_id, CAST(unnest(every_month) AS DATE) AS month
            FROM (
                SELECT location_id,
                       generate_series(min(month), max(month), INTERVAL 1 MONTH) AS every_month
                FROM report_station_month GROUP BY ALL
            )
        ) LEFT JOIN report_station_month USING (location_id, month)
        GROUP BY ALL ORDER BY id""",
    # The last 120 mornings, for the chart of estimates next to what was measured later.
    "replay": """
        SELECT city, ahead, list(CAST(morning + ahead AS VARCHAR) ORDER BY morning) AS day,
               list(round(actual, 1) ORDER BY morning) AS actual,
               list(round(estimate, 1) ORDER BY morning) AS estimate,
               list(round(low, 1) ORDER BY morning) AS low,
               list(round(high, 1) ORDER BY morning) AS high
        FROM outlook_replay
        WHERE as_issued AND ahead IN (0, 1, 3)
          AND morning > (SELECT max(morning) FROM outlook_replay) - 120
        GROUP BY ALL ORDER BY ALL""",
}


def rows(con, query: str) -> list[dict]:
    result = con.execute(query)
    names = [column[0] for column in result.description]
    return [dict(zip(names, row, strict=True)) for row in result.fetchall()]


def run(con) -> None:
    run_sql(con, "30_reports.sql")
    [readings] = rows(
        con,
        "SELECT count(*) AS count, CAST(max(measured_at) AS VARCHAR) AS newest "
        "FROM raw_measurement",
    )
    summary = {
        "built_at": pd.Timestamp.now(tz=TIMEZONE).strftime("%Y-%m-%d %H:%M"),
        "readings": readings,
        **{name: rows(con, query) for name, query in SUMMARY.items()},
    }
    reports.write("summary", summary)

    page = {
        **reports.read("summary"),
        **{name: rows(con, query) for name, query in PAGE.items()},
        "forecast": reports.read("forecast"),
        "outlook": reports.read("outlook"),
    }
    # A script instead of a .json file, so the page also opens by double-click (file://).
    text = json.dumps(reports.tidy(page), ensure_ascii=False, separators=(",", ":"), default=str)
    DASHBOARD_DATA.write_text(f"window.VNAIR = {text};\n", encoding="utf-8")
