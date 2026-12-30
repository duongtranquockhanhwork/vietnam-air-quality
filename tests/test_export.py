"""The whole pipeline after the download, on made-up readings: tables, reports and data.js."""

import json

import pandas as pd
import pytest

from vnair import db, export, forecast, outlook, reports, transform
from vnair.config import Sources, load_sources

TODAY = "2026-01-24"
MONITORS = [7441, 7440]  # 2017 to 2020 is enough for two test years
SENSORS = [2161290, 2161291, 2161292, 3276359]  # three in Hanoi, one in Ho Chi Minh City

# A slow wave, a daily cycle and some noise, in µg/m³.
LEVEL = """
    35 + 15 * sin(epoch({time}) / 86400 / 9) + 5 * sin(epoch({time}) / 86400 * 6.283)
    + hash({time}, {salt}) % 100 / 10"""


def hourly(first: str, last: str) -> str:
    return (
        f"generate_series(TIMESTAMPTZ '{first} 01:00+07', TIMESTAMPTZ '{last} 00:00+07', "
        "INTERVAL 1 HOUR)"
    )


def fill(con) -> None:
    for ids, first, last in [
        (MONITORS, "2017-01-01", "2021-01-01"), (SENSORS, "2025-05-01", "2026-01-21"),
    ]:
        con.execute(f"""
            INSERT INTO raw_measurement
            SELECT id, 'x', time, 21, 105.8, 'µg/m³', {LEVEL.format(time='time', salt='id')}, 'test'
            FROM (SELECT unnest({hourly(first, last)}) AS time), unnest({ids}) AS station(id)""")
    con.execute(f"""
        INSERT INTO raw_grid
        SELECT 'cams_global', 'pm2_5', city, time,
               1.4 * ({LEVEL.format(time='time', salt="'cams'")}), 'test'
        FROM (SELECT unnest({hourly("2025-05-01", "2026-01-29")}) AS time), dim_city""")
    con.execute(f"""
        INSERT INTO raw_forecast
        SELECT city, run_at, time, 1.4 * ({LEVEL.format(time='time', salt="'run'")}), 'test'
        FROM (
            SELECT city, run_at,
                   unnest(generate_series(run_at, run_at + INTERVAL 5 DAY, INTERVAL 1 HOUR)) AS time
            FROM dim_city, (SELECT unnest(generate_series(
                TIMESTAMPTZ '2025-11-20 12:00Z', TIMESTAMPTZ '2026-01-23 12:00Z', INTERVAL 1 DAY
            )) AS run_at)
            WHERE city IN ('Hanoi', 'Ho Chi Minh City')
        )""")
    con.execute(f"""
        INSERT INTO raw_grid
        SELECT 'copernicus_era5', variable, city, time, hash(time, variable) % 20, 'test'
        FROM (SELECT unnest({hourly("2017-01-01", "2021-01-01")}) AS time),
             unnest(['temperature_2m', 'dew_point_2m', 'precipitation', 'wind_u_component_10m',
                     'wind_v_component_10m']) AS names(variable),
             dim_city
        WHERE city IN ('Hanoi', 'Ho Chi Minh City')""")


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    """The object that the dashboard reads."""
    folder = tmp_path_factory.mktemp("output")
    con = db.connect(":memory:")
    shipped = load_sources()
    used = [station for station in shipped.stations if station.id in MONITORS + SENSORS]
    db.load_dimensions(con, Sources(used, shipped.cities))
    fill(con)
    transform.build(con)
    assert transform.check(con) == []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(reports, "REPORTS_DIR", folder)
        patch.setattr(export, "DASHBOARD_DATA", folder / "data.js")
        forecast.run(con)
        outlook.run(con, pd.Timestamp(TODAY))
        export.run(con)
    con.close()
    script = (folder / "data.js").read_text(encoding="utf-8")
    assert script.startswith("window.VNAIR = ")
    return json.loads(script.removeprefix("window.VNAIR = ").rstrip().removesuffix(";"))


def test_series_have_one_value_per_day(page):
    [hanoi] = [s for s in page["series"] if (s["city"], s["source"]) == ("Hanoi", "local")]
    assert hanoi["start"] == "2025-05-01"
    assert len(hanoi["pm25"]) == len(hanoi["stations"]) == 265  # to 20 January
    assert set(hanoi["stations"]) == {3}


def test_estimates_continue_where_the_readings_stop(page):
    assert page["outlook"]["today"] == TODAY
    for city in forecast.REFERENCE_STATIONS:
        days = [day["day"] for day in page["outlook"]["cities"][city]["days"]]
        assert (days[0], days[-1], len(days)) == ("2026-01-21", "2026-01-27", 7)


def test_replay_on_the_page_holds_only_mornings_with_an_archived_run(page):
    [today] = [r for r in page["replay"] if (r["city"], r["ahead"]) == ("Hanoi", 0)]
    assert today["day"][0] == "2025-11-21"  # the morning after the first run
    assert len(today["day"]) == len(today["actual"]) == len(today["low"])


def test_every_name_on_the_page_has_a_vietnamese_label(page):
    names = {row["name"]: row["name_vi"] for row in page["names"]}
    shown = {row["name"] for row in page["stations"]} | {row["city"] for row in page["city_model"]}
    assert shown <= names.keys()
    assert names["Ho Chi Minh City"] == "TP. Hồ Chí Minh"


def test_model_ranking_covers_twelve_months_or_fewer(page):
    assert len(page["city_model"]) == 6
    for row in page["city_model"]:
        assert row["last_day"] == "2025-12-31"  # January is not complete yet


def test_reports_have_no_nan_and_few_digits():
    assert reports.tidy({"a": [float("nan"), 1.23456789, "x"], "b": None}) == {
        "a": [None, 1.2346, "x"], "b": None,
    }
