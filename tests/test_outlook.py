import numpy as np
import pandas as pd
import pytest

from vnair import outlook

DAYS = pd.date_range("2025-01-01", "2026-01-24")
TODAY = pd.Timestamp("2026-01-20")  # the model runs to four days ahead


@pytest.fixture
def model():
    """Synthetic series, used only to test the code."""
    noise = np.random.default_rng(1).normal(0, 0.3, len(DAYS))
    return pd.Series(np.exp(3.4 + 0.5 * np.sin(np.arange(len(DAYS)) / 9) + noise), DAYS)


@pytest.fixture
def measured(model):
    """What the archive holds on the morning of TODAY: 70% of the model, plus noise."""
    noise = np.random.default_rng(2).normal(0, 0.15, len(DAYS))
    values = model * 0.7 * np.exp(noise)
    return values.where(DAYS <= TODAY - pd.Timedelta(days=outlook.ARCHIVE_DELAY))


@pytest.fixture
def no_runs():
    return pd.DataFrame(index=pd.DatetimeIndex([]))


@pytest.mark.parametrize("ahead", outlook.AHEAD)
def test_features_never_use_unpublished_readings(measured, model, ahead):
    morning = pd.Timestamp("2025-08-15")
    published = morning - pd.Timedelta(days=outlook.ARCHIVE_DELAY)
    known = measured.where(measured.index <= published)
    everything = outlook.build_features(measured, model, ahead).loc[morning, outlook.FEATURES]
    limited = outlook.build_features(known, model, ahead).loc[morning, outlook.FEATURES]
    pd.testing.assert_series_equal(everything, limited)
    assert everything["last"] == np.log1p(measured[published])


def test_target_and_model_belong_to_the_estimated_day(measured, model):
    rows = outlook.build_features(measured, model, ahead=2)
    row = rows.loc["2025-08-15"]
    assert row["target"] == measured["2025-08-17"]
    assert row["model"] == np.log1p(model["2025-08-17"])
    assert row["model_before"] == np.log1p(model["2025-08-16"])


def test_replay_uses_the_model_as_it_was_issued(measured, model):
    rows = outlook.build_features(measured, model, ahead=1)
    issued = pd.DataFrame({0: [11.0], 1: [22.0]}, index=[pd.Timestamp("2025-08-15")])
    changed = outlook.as_issued(rows, issued, ahead=1)
    assert np.expm1(changed.loc["2025-08-15", ["model_before", "model"]]).tolist() == (
        pytest.approx([11, 22])
    )
    pd.testing.assert_frame_equal(changed.drop(issued.index), rows.drop(issued.index))


def test_replay_trains_only_on_days_published_before_the_month(
    measured, model, no_runs, monkeypatch
):
    trained = []
    original = outlook.fit

    def spy(rows):
        trained.append(rows.index.max())
        return original(rows)

    monkeypatch.setattr(outlook, "fit", spy)
    monkeypatch.setattr(outlook, "AHEAD", [3])
    result = outlook.replay(measured, model, no_runs)
    months = sorted({day.to_period("M") for day in result.index})
    assert [str(month) for month in months] == ["2025-10", "2025-11", "2025-12", "2026-01"]
    for month, newest in zip(months, trained, strict=True):
        target_day = newest + pd.Timedelta(days=3)
        assert target_day + pd.Timedelta(days=outlook.ARCHIVE_DELAY) <= month.start_time


def test_estimates_beat_both_guesses_when_the_model_is_only_biased(measured, model, no_runs):
    rows = outlook.replay(measured, model, no_runs)
    result = outlook.score(rows[rows["ahead"] == 0])
    assert result["estimate_mae"] < min(result["cams_mae"], result["persistence_mae"]) / 2
    assert 0.65 < result["range_coverage"] < 0.95


def test_next_days_cover_the_gap_today_and_three_days_ahead(measured, model, no_runs):
    past = outlook.replay(measured, model, no_runs)
    days = outlook.next_days(measured, model, past, TODAY)
    assert [day["ahead"] for day in days] == [-3, -2, -1, 0, 1, 2, 3]
    assert (days[0]["day"], days[-1]["day"]) == ("2026-01-17", "2026-01-23")
    assert all(day["low"] < day["estimate"] < day["high"] for day in days)


def test_no_estimate_when_the_stations_have_been_silent_for_long(measured, model, no_runs):
    past = outlook.replay(measured, model, no_runs)
    silent = measured.where(measured.index < TODAY - pd.Timedelta(days=30))
    assert outlook.next_days(silent, model, past, TODAY) == []


def test_a_range_needs_enough_past_errors():
    few = pd.DataFrame({"actual": [1.0] * 10, "estimate": [1.0] * 10})
    assert np.isnan(outlook.error_range(few)).all()
