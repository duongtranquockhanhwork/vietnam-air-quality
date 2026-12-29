import numpy as np
import pandas as pd
import pytest

from vnair import forecast


@pytest.fixture
def daily():
    """Synthetic series, used only to test the code."""
    days = pd.date_range("2017-01-01", "2020-12-31")
    noise = np.random.default_rng(1).normal(0, 0.2, len(days)).cumsum() * 0.2
    pm25 = np.exp(3.3 + 0.4 * np.cos(2 * np.pi * days.day_of_year / 365) + noise)
    return pd.DataFrame({"day": days, "pm25": pm25, "pm25_evening": pm25 * 1.1})


@pytest.fixture
def weather(daily):
    rng = np.random.default_rng(2)
    values = {name: rng.normal(size=len(daily)) for name in forecast.WEATHER}
    return pd.DataFrame({"day": daily["day"], **values})


def test_target_is_the_next_day_and_gaps_stay_gaps(daily):
    features = forecast.build_features(daily.drop(index=5))
    assert features["target"].iloc[0] == daily["pm25"].iloc[1]
    assert np.isnan(features["target"].loc["2017-01-05"])  # the 6th is missing
    assert pd.Timestamp("2017-01-06") not in features.index
    assert np.isnan(features["lag1"].loc["2017-01-07"])


def test_live_features_never_use_the_future(daily, weather):
    cut = pd.Timestamp("2019-06-30")
    columns = forecast.HISTORY + forecast.WEATHER_TODAY
    full = forecast.build_features(daily, weather)
    known = forecast.build_features(daily[daily["day"] <= cut], weather[weather["day"] <= cut])
    pd.testing.assert_frame_equal(
        full.loc[:cut, columns], known[columns], check_freq=False
    )


def test_backtest_trains_only_on_earlier_years(daily, weather, monkeypatch):
    seen = []
    original = forecast.fit

    def spy(name, train):
        seen.append(train.index.max() + pd.Timedelta(days=1))
        return original(name, train)

    monkeypatch.setattr(forecast, "fit", spy)
    result = forecast.backtest(forecast.build_features(daily, weather))
    assert sorted(result["year"].unique()) == [2019, 2020]
    assert sorted({day.year for day in seen}) == [2018, 2019]
    assert not result[["persistence", "climatology", "ridge"]].isna().any().any()


def test_skill_is_zero_for_the_baseline_and_one_for_a_perfect_model():
    frame = pd.DataFrame({"actual": [10.0, 20], "persistence": [12.0, 16], "perfect": [10.0, 20]})
    assert forecast.skill(frame, "persistence") == 0
    assert forecast.skill(frame, "perfect") == 1
