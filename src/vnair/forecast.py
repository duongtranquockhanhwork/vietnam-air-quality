"""Forecast tomorrow's mean PM2.5 and test it against simple baselines.

The forecast is made at midnight, when day D has ended, for day D+1.

Three steps:
1. backtest  - rolling origin on the long US monitor records: train on every year before
               the test year, predict that year, move on. Data is never shuffled.
2. transfer  - train on the US monitors, predict other sensors in 2025-26 that the model
               has never seen.
3. latest    - predict the day after the last archived day.
"""

import json

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .config import REPORTS_DIR

REFERENCE_STATIONS = {"Hanoi": 7441, "Ho Chi Minh City": 7440}
FIRST_TEST_YEAR = 2019
MIN_TEST_DAYS = 60
MAX_AGE_DAYS = 14
TRANSFER_START = "2025-05-01"  # after the last day of both US monitors
DEPLOYED = "ridge"

HISTORY = [
    "today", "evening", "lag1", "lag2", "lag3", "lag6", "mean3", "mean7", "season_sin",
    "season_cos",
]
WEATHER = ["temperature", "dew_point", "rain", "wind_speed", "wind_u", "wind_v"]
WEATHER_TODAY = [f"{name}_today" for name in WEATHER]
WEATHER_NEXT = [f"{name}_next" for name in WEATHER]

BASELINES = {
    "persistence": "Tomorrow equals today",
    "mean7": "Mean of the last 7 days",
    "climatology": "Usual level for the month",
}
MODELS = {
    "ridge": ("Ridge, PM2.5 history", HISTORY),
    "boosting": ("Boosted trees, PM2.5 history", HISTORY),
    "ridge_weather": ("Ridge, history + today's weather", HISTORY + WEATHER_TODAY),
    # Uses the weather that actually happened tomorrow. It cannot be run live: it shows how
    # much a perfect weather forecast could add.
    "ridge_oracle": (
        "Ridge, history + tomorrow's actual weather", HISTORY + WEATHER_TODAY + WEATHER_NEXT
    ),
}


def build_features(daily: pd.DataFrame, weather: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per day D that has a value. `target` is day D+1 and may be missing.

    `daily` has columns day, pm25, pm25_evening. Missing days stay missing, so "lag1" is
    always yesterday and never just "the previous row".
    """
    series = daily.assign(day=pd.to_datetime(daily["day"])).set_index("day").sort_index()
    series = series.asfreq("D")
    pm = series["pm25"]
    out = pd.DataFrame({
        "today": pm,
        "evening": series["pm25_evening"],
        "lag1": pm.shift(1),
        "lag2": pm.shift(2),
        "lag3": pm.shift(3),
        "lag6": pm.shift(6),
        "mean3": pm.rolling(3, min_periods=1).mean(),
        "mean7": pm.rolling(7, min_periods=1).mean(),
    })
    out = np.log1p(out)
    # Season of the day being predicted, which is known in advance.
    angle = 2 * np.pi * (out.index + pd.Timedelta(days=1)).day_of_year / 365.25
    out["season_sin"], out["season_cos"] = np.sin(angle), np.cos(angle)
    if weather is not None:
        weather = weather.assign(day=pd.to_datetime(weather["day"])).set_index("day")
        weather = weather.reindex(out.index.union(out.index + pd.Timedelta(days=1)))
        for name in WEATHER:
            out[f"{name}_today"] = weather[name].reindex(out.index)
            out[f"{name}_next"] = weather[name].shift(-1).reindex(out.index)
    out["target"] = pm.shift(-1)
    return out[pm.notna()]


def make_model(name: str):
    if name == "boosting":
        return HistGradientBoostingRegressor(
            learning_rate=0.05, max_iter=200, max_leaf_nodes=15, min_samples_leaf=30,
            random_state=0,
        )
    return make_pipeline(
        SimpleImputer(strategy="median"), StandardScaler(), RidgeCV(np.logspace(-2, 3, 11))
    )


def fit(name: str, train: pd.DataFrame):
    """Fit on log values: pollution is skewed, and a few extreme days would dominate."""
    train = train[train["target"].notna()]
    return make_model(name).fit(train[MODELS[name][1]], np.log1p(train["target"]))


def predict(name: str, model, rows: pd.DataFrame) -> np.ndarray:
    return np.expm1(model.predict(rows[MODELS[name][1]]))


def baseline_predictions(train: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    train = train[train["target"].notna()]
    by_month = train["target"].groupby((train.index + pd.Timedelta(days=1)).month).median()
    months = (rows.index + pd.Timedelta(days=1)).month
    return pd.DataFrame({
        "persistence": np.expm1(rows["today"]),
        "mean7": np.expm1(rows["mean7"]),
        "climatology": pd.Series(months, index=rows.index).map(by_month),
    })


def backtest(features: pd.DataFrame) -> pd.DataFrame:
    """Every model predicts the same days, always from data before the test year."""
    folds = []
    target_year = (features.index + pd.Timedelta(days=1)).year
    for year in range(FIRST_TEST_YEAR, target_year.max() + 1):
        train = features[target_year < year]
        test = features[(target_year == year) & features["target"].notna()]
        if len(test) < MIN_TEST_DAYS:
            continue
        fold = baseline_predictions(train, test)
        for name in MODELS:
            fold[name] = predict(name, fit(name, train), test)
        fold["actual"], fold["year"], fold["train_days"] = test["target"], year, len(train)
        folds.append(fold)
    return pd.concat(folds)


def skill(predictions: pd.DataFrame, name: str) -> float:
    """Share of the persistence error that is removed. Below 0 means worse."""
    error = (predictions[name] - predictions["actual"]).abs().mean()
    baseline = (predictions["persistence"] - predictions["actual"]).abs().mean()
    return 1 - error / baseline


def skill_interval(predictions: pd.DataFrame, name: str, draws: int = 1000) -> list[float]:
    """95% interval from resampling whole weeks, since neighbouring days are not independent."""
    weeks = [week for _, week in predictions.groupby(predictions.index.to_period("W"))]
    model = np.array([(w[name] - w["actual"]).abs().sum() for w in weeks])
    base = np.array([(w["persistence"] - w["actual"]).abs().sum() for w in weeks])
    picks = np.random.default_rng(0).integers(0, len(weeks), (draws, len(weeks)))
    samples = 1 - model[picks].sum(axis=1) / base[picks].sum(axis=1)
    return [float(q) for q in np.quantile(samples, [0.025, 0.975])]


def score(predictions: pd.DataFrame, names: list[str]) -> list[dict]:
    labels = BASELINES | {name: label for name, (label, _) in MODELS.items()}
    rows = []
    for name in names:
        error = predictions[name] - predictions["actual"]
        rows.append({
            "model": name,
            "label": labels[name],
            "mae": float(error.abs().mean()),
            "rmse": float(np.sqrt((error**2).mean())),
            "skill": float(skill(predictions, name)),
            "skill_ci": skill_interval(predictions, name),
        })
    return rows


def _daily(con, station_id: int) -> pd.DataFrame:
    return con.execute(
        "SELECT day, pm25, pm25_evening FROM station_day WHERE location_id = ? ORDER BY day",
        [station_id],
    ).df()


def run(con) -> dict:
    report = {"backtest": {}, "transfer": [], "latest": []}
    newest = pd.Timestamp(con.execute("SELECT max(day) FROM station_day").fetchall()[0][0])
    for city, station_id in REFERENCE_STATIONS.items():
        weather = con.execute("SELECT * FROM weather_day WHERE city = ?", [city]).df()
        reference = build_features(_daily(con, station_id), weather)
        tested = backtest(reference)
        by_year = [
            {"year": int(year), "days": len(fold), "train_days": int(fold["train_days"].iloc[0]),
             "persistence_mae": float((fold["persistence"] - fold["actual"]).abs().mean()),
             "model_mae": float((fold[DEPLOYED] - fold["actual"]).abs().mean())}
            for year, fold in tested.groupby("year")
        ]
        report["backtest"][city] = {
            "days": len(tested),
            "scores": score(tested, [*BASELINES, *MODELS]),
            "by_year": by_year,
        }

        # Ratio of actual to predicted in the backtest gives an 80% range for new forecasts.
        ratio = (tested["actual"] + 1) / (tested[DEPLOYED] + 1)
        low, high = (float(q) for q in np.quantile(ratio, [0.1, 0.9]))
        model = fit(DEPLOYED, reference)

        others = con.execute(
            "SELECT location_id, name FROM station_coverage WHERE city = ? AND usable "
            "AND kind <> 'reference' AND last_day >= ? ORDER BY location_id",
            [city, TRANSFER_START],
        ).fetchall()
        for other_id, name in others:
            rows = build_features(_daily(con, other_id))
            rows = rows[rows.index >= TRANSFER_START]
            scored = rows[rows["target"].notna()]
            if len(scored) < MIN_TEST_DAYS:
                continue
            result = pd.DataFrame({
                "persistence": np.expm1(scored["today"]),
                DEPLOYED: predict(DEPLOYED, model, scored),
                "actual": scored["target"],
            })
            inside = result["actual"].between(
                (result[DEPLOYED] + 1) * low - 1, (result[DEPLOYED] + 1) * high - 1
            )
            baseline, ridge = score(result, ["persistence", DEPLOYED])
            report["transfer"].append({
                "city": city, "station": name, "days": len(result),
                "persistence_mae": baseline["mae"], "model_mae": ridge["mae"],
                "skill": ridge["skill"], "skill_ci": ridge["skill_ci"],
                "range_coverage": float(inside.mean()),
            })
            last = rows.iloc[[-1]]
            if newest - last.index[0] > pd.Timedelta(days=MAX_AGE_DAYS):
                continue  # the station has stopped reporting
            value = float(predict(DEPLOYED, model, last)[0])
            report["latest"].append({
                "city": city, "station": name,
                "from_day": str(last.index[0].date()),
                "for_day": str((last.index[0] + pd.Timedelta(days=1)).date()),
                "today": float(np.expm1(last["today"].iloc[0])), "forecast": value,
                "low": max((value + 1) * low - 1, 0), "high": (value + 1) * high - 1,
            })
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "forecast.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return report
