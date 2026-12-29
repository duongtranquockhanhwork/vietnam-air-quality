"""Write the dashboard data and the summary used by the README."""

import json
from datetime import UTC, datetime

from .config import DASHBOARD_DATA, REPORTS_DIR
from .db import run_sql

QUERIES = {
    "daily": """
        SELECT city, CAST(day AS VARCHAR) AS day, round(m.pm25, 1) AS model,
               round(c.pm25, 1) AS measured, c.stations
        FROM model_day m
        LEFT JOIN (SELECT * FROM city_day WHERE source = 'local') c USING (city, day)
        WHERE day >= DATE '2025-01-01' AND city IN ('Hanoi', 'Ho Chi Minh City')
        ORDER BY city, day""",
    "months": """
        SELECT city, source, year, month, round(pm25, 1) AS pm25, days
        FROM report_month ORDER BY city, source, year, month""",
    "years": "SELECT city, source, year, round(pm25, 1) AS pm25, days "
             "FROM report_year ORDER BY ALL",
    "season": "SELECT city, month, round(pm25, 1) AS pm25, years FROM report_season ORDER BY ALL",
    "hours": "SELECT city, season, hour, round(pm25, 1) AS pm25 FROM report_hour ORDER BY ALL",
    "exceed": "SELECT * REPLACE (CAST(first_day AS VARCHAR) AS first_day, "
              "CAST(last_day AS VARCHAR) AS last_day) FROM report_exceed ORDER BY ALL",
    "model": "SELECT * REPLACE (CAST(first_day AS VARCHAR) AS first_day, "
             "CAST(last_day AS VARCHAR) AS last_day) FROM report_model ORDER BY ALL",
    "cities": """
        SELECT city, round(avg(pm25), 1) AS model, count(*) AS days
        FROM model_day WHERE day BETWEEN DATE '2025-12-01' AND DATE '2026-11-30'
        GROUP BY city ORDER BY model DESC""",
    "agreement": "SELECT * FROM report_agreement ORDER BY ALL",
    "cleaning": "SELECT * FROM report_cleaning ORDER BY ALL",
    "issues": """
        SELECT coalesce(issue, 'valid') AS issue, count(*) AS hours
        FROM hourly GROUP BY ALL ORDER BY hours DESC""",
    "stations": """
        SELECT location_id AS id, name, city, kind, CAST(first_day AS VARCHAR) AS first_day,
               CAST(last_day AS VARCHAR) AS last_day, valid_days, usable
        FROM station_coverage ORDER BY city, kind DESC, valid_days DESC""",
}


def rows(con, query: str) -> list[dict]:
    result = con.execute(query)
    names = [column[0] for column in result.description]
    return [dict(zip(names, row, strict=True)) for row in result.fetchall()]


def run(con) -> None:
    run_sql(con, "30_reports.sql")
    data = {name: rows(con, query) for name, query in QUERIES.items()}
    data["readings"] = rows(
        con,
        "SELECT count(*) AS n, CAST(max(measured_at) AS VARCHAR) AS newest FROM raw_measurement",
    )[0]
    data["generated_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")

    REPORTS_DIR.mkdir(exist_ok=True)
    summary = {k: v for k, v in data.items() if k not in ("daily", "months", "stations")}
    (REPORTS_DIR / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    data["forecast"] = json.loads((REPORTS_DIR / "forecast.json").read_text(encoding="utf-8"))
    # A script instead of a .json file, so the page also opens by double-click (file://).
    DASHBOARD_DATA.write_text(
        "window.VNAIR = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
