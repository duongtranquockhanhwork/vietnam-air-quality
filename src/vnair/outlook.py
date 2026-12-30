"""Estimate the days the station archive has not published yet, today, and the next three.

OpenAQ releases each day 72 hours after it ends, so on any morning the newest measured day is
four days old. The CAMS model already covers the days since then and three days ahead, but it is
biased. A ridge regression corrects it, using the last measured value and how far off CAMS has
been over the past week and month.

`ahead` counts days from the morning of the estimate: -3 is the oldest day still missing from the
archive, 0 is today, and 3 is the last day that a CAMS run covers completely.

The replay makes the same estimates for past mornings, using only what was known on each one.
"""

import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import reports
from .config import TIMEZONE
from .forecast import REFERENCE_STATIONS, skill, skill_interval

ARCHIVE_DELAY = 4  # days from the newest published day to the morning of the estimate
AHEAD = range(-3, 4)
FEATURES = ["last", "bias7", "bias30", "model", "model_before"]
FIRST_REPLAY = "2025-10-01"
MIN_DAYS = 60  # needed to fit a model, and to turn past errors into a range


def build_features(measured: pd.Series, model: pd.Series, ahead: int) -> pd.DataFrame:
    """One row per morning. Both series hold one value per day, with gaps left empty."""
    log_measured, log_model = np.log1p(measured), np.log1p(model)
    bias = log_measured - log_model
    rows = pd.DataFrame({
        "last": log_measured.ffill(limit=6),
        "bias7": bias.rolling(7, min_periods=1).mean(),
        "bias30": bias.rolling(30, min_periods=7).mean(),
    }).shift(ARCHIVE_DELAY)
    rows["model"] = log_model.shift(-ahead)
    rows["model_before"] = log_model.shift(1 - ahead)
    rows["target"] = measured.shift(-ahead)
    return rows


def as_issued(rows: pd.DataFrame, issued: pd.DataFrame, ahead: int) -> pd.DataFrame:
    """Replace the model values with what the newest run said on each morning.

    The merged CAMS series is overwritten by fresher runs. Testing on it would flatter the
    estimates for tomorrow and later. `issued` has one row per morning, one column per `ahead`.
    Mornings without an archived run keep the merged value.
    """
    rows = rows.copy()
    for column, day in (("model", ahead), ("model_before", ahead - 1)):
        if day in issued:
            known = np.log1p(issued[day]).reindex(rows.index)
            rows[column] = known.fillna(rows[column])
    return rows


def fit(rows: pd.DataFrame):
    rows = rows.dropna(subset=[*FEATURES, "target"])
    model = make_pipeline(StandardScaler(), RidgeCV(np.logspace(-2, 3, 11)))
    return model.fit(rows[FEATURES], np.log1p(rows["target"]))


def error_range(past: pd.DataFrame) -> tuple[float, float]:
    """Factors that turn an estimate into an 80% range, from actual / estimate in the past."""
    if len(past) < MIN_DAYS:
        return np.nan, np.nan
    ratio = (past["actual"] + 1) / (past["estimate"] + 1)
    return tuple(np.quantile(ratio, [0.1, 0.9]))


def estimate(rows: pd.DataFrame, model, factors: tuple[float, float]) -> pd.DataFrame:
    value = np.expm1(model.predict(rows[FEATURES]))
    low, high = factors
    return pd.DataFrame({
        "persistence": np.expm1(rows["last"]),
        "cams": np.expm1(rows["model"]),
        "estimate": value,
        "low": np.maximum((value + 1) * low - 1, 0),
        "high": (value + 1) * high - 1,
        "actual": rows["target"],
    })


def replay(measured: pd.Series, model: pd.Series, issued: pd.DataFrame) -> pd.DataFrame:
    """Estimates for every past morning, refitted each month on the days published by then."""
    parts = []
    for ahead in AHEAD:
        rows = build_features(measured, model, ahead)
        known = as_issued(rows, issued, ahead).dropna(subset=[*FEATURES, "target"])
        done = []
        for month in pd.period_range(FIRST_REPLAY, known.index.max(), freq="M"):
            # A morning counts as past only if its target day was published before the month.
            cutoff = month.start_time - pd.Timedelta(days=ARCHIVE_DELAY + ahead)
            train = rows[:cutoff].dropna(subset=[*FEATURES, "target"])
            test = known[known.index.to_period("M") == month]
            if len(train) < MIN_DAYS or test.empty:
                continue
            past = pd.concat(done)[:cutoff] if done else pd.DataFrame()
            result = estimate(test, fit(train), error_range(past))
            done.append(result.assign(ahead=ahead, as_issued=test.index.isin(issued.index)))
        parts += done
    return pd.concat(parts)


def score(rows: pd.DataFrame) -> dict:
    ranged = rows[rows["low"].notna()]
    inside = ranged["actual"].between(ranged["low"], ranged["high"])
    return {
        "days": len(rows),
        **{
            f"{name}_mae": float((rows[name] - rows["actual"]).abs().mean())
            for name in ("persistence", "cams", "estimate")
        },
        "skill": float(skill(rows, "estimate")),
        "skill_ci": skill_interval(rows, "estimate"),
        "range_coverage": float(inside.mean()) if len(ranged) else None,
    }


def next_days(
    measured: pd.Series, model: pd.Series, past: pd.DataFrame, today: pd.Timestamp
) -> list[dict]:
    """The estimates shown on the page, with ranges taken from the replayed errors."""
    days = []
    for ahead in AHEAD:
        rows = build_features(measured, model, ahead)
        now = rows[rows.index == today].dropna(subset=FEATURES)
        if now.empty:
            continue  # the stations were silent for a week, or CAMS is late
        factors = error_range(past[past["ahead"] == ahead])
        result = estimate(now, fit(rows), factors).iloc[0]
        days.append({
            "day": str((today + pd.Timedelta(days=ahead)).date()),
            "ahead": ahead,
            **{name: float(result[name]) for name in ("estimate", "low", "high")},
        })
    return days


def load_city(con, city: str) -> tuple[pd.Series, pd.Series, pd.DataFrame]:
    """Measured days, CAMS days, and CAMS as issued (morning by days ahead)."""
    def series(query: str) -> pd.Series:
        frame = con.execute(query, [city]).df()
        return frame.set_index(pd.to_datetime(frame["day"]))["pm25"]

    measured = series("SELECT day, pm25 FROM city_day WHERE city = ? AND source = 'local'")
    model = series("SELECT day, pm25 FROM model_day WHERE city = ?")
    index = pd.date_range(min(measured.index.min(), model.index.min()), model.index.max())
    issued = con.execute(
        "SELECT morning, day - morning AS ahead, pm25 FROM issued_day WHERE city = ?", [city]
    ).df()
    issued = issued.assign(morning=pd.to_datetime(issued["morning"])).pivot(
        index="morning", columns="ahead", values="pm25"
    )
    return measured.reindex(index), model.reindex(index), issued


def run(con, today: pd.Timestamp | None = None) -> dict:
    today = today or pd.Timestamp.now(tz=TIMEZONE).tz_localize(None).normalize()
    report = {"today": str(today.date()), "cities": {}}
    replays = []
    for city in REFERENCE_STATIONS:
        measured, model, issued = load_city(con, city)
        past = replay(measured, model, issued)
        live = past[past["as_issued"]]
        same_day = past[past["ahead"] == 0]
        report["cities"][city] = {
            "days": next_days(measured, model, past, today),
            # Every distance is scored on the same mornings, with CAMS as it was issued.
            "replay": {
                "first_morning": str(live.index.min().date()) if len(live) else None,
                "last_morning": str(live.index.max().date()) if len(live) else None,
                "by_ahead": [
                    {"ahead": int(ahead), **score(rows)} for ahead, rows in live.groupby("ahead")
                ],
            },
            # A longer test, only for the current day: earlier CAMS runs are not archived.
            "same_day": {"first_morning": str(same_day.index.min().date()), **score(same_day)},
        }
        replays.append(past.rename_axis("morning").reset_index().assign(city=city))

    con.register("replays", pd.concat(replays))
    con.execute(
        "CREATE OR REPLACE TABLE outlook_replay AS SELECT city, CAST(morning AS DATE) AS morning, "
        "CAST(ahead AS INTEGER) AS ahead, actual, estimate, low, high, as_issued FROM replays"
    )
    con.unregister("replays")
    reports.write("outlook", report)
    return report
