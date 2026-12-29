from datetime import date

import pytest

from vnair import transform


def hours(con, station=1):
    query = "SELECT pm25, issue FROM hourly WHERE location_id = ? ORDER BY local_hour"
    return con.execute(query, [station]).fetchall()


def test_error_codes_become_missing_not_zero(con, add_readings):
    # Regression: greatest(NULL, 0) is 0 in DuckDB, which once turned errors into clean air.
    add_readings([20, -999, 985, -9999, 30])
    transform.build(con)
    assert hours(con) == [
        (20, None), (None, "sentinel"), (None, "sentinel"), (None, "sentinel"), (30, None)
    ]


def test_small_negatives_are_floored_and_large_ones_rejected(con, add_readings):
    add_readings([5, -3, -50, 901])
    transform.build(con)
    assert hours(con) == [(5, None), (0, None), (None, "out_of_range"), (None, "out_of_range")]


def test_stuck_sensor_needs_eight_equal_hours(con, add_readings):
    add_readings([36] * 8 + [40] + [12] * 7)
    transform.build(con)
    assert [issue for _, issue in hours(con)] == ["stuck"] * 8 + [None] * 8


def test_equal_values_across_a_gap_are_not_stuck(con, add_readings):
    add_readings([36] * 5, start="2025-01-20 01:00")
    add_readings([36] * 5, start="2025-01-20 12:00")
    transform.build(con)
    assert {issue for _, issue in hours(con)} == {None}


def test_lonely_spike_is_rejected_but_a_real_episode_is_kept(con, add_readings):
    add_readings([30, 400, 35, 40, 150, 300, 280, 120])
    transform.build(con)
    assert [issue for _, issue in hours(con)] == [None, "spike"] + [None] * 6


def test_hour_ending_at_midnight_belongs_to_the_day_before(con, add_readings):
    add_readings(range(1, 25), start="2025-01-20 01:00")  # last reading is 00:00 on the 21st
    transform.build(con)
    result = con.execute("SELECT day, pm25, pm25_evening, valid_hours FROM station_day").fetchall()
    assert result == [(date(2025, 1, 20), 12.5, 21.5, 24)]


@pytest.mark.parametrize(("valid", "days"), [(18, 1), (17, 0)])
def test_daily_mean_needs_18_hours(con, add_readings, valid, days):
    add_readings(range(10, 10 + valid))
    transform.build(con)
    assert con.execute("SELECT count(*) FROM station_day").fetchall() == [(days,)]


def test_sub_hourly_readings_are_averaged(con, add_readings):
    add_readings([10, 20, 30, 40], start="2025-01-20 00:15", freq="15min")
    transform.build(con)
    assert hours(con) == [(25, None)]


def test_repeated_reading_counts_once(con, add_readings):
    add_readings([10])
    add_readings([10])
    transform.build(con)
    assert hours(con) == [(10, None)]


def test_readings_from_the_old_address_are_dropped(con, add_readings):
    add_readings([10, 20], station=2, start="2025-01-09 12:00")
    add_readings([30], station=2, start="2025-01-20 12:00")
    transform.build(con)
    assert hours(con, 2) == [(None, "before_move"), (None, "before_move"), (30, None)]


def test_check_reports_a_wrong_unit(con, add_readings):
    add_readings([10])
    con.execute("UPDATE raw_measurement SET units = 'ppm'")
    transform.build(con)
    assert any("unit" in failure for failure in transform.check(con))
