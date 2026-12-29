# Vietnam air quality

A data pipeline that collects PM2.5 (fine dust) readings for Vietnamese cities, rejects faulty ones, compares them with a global air quality model, and tests whether tomorrow's level can be forecast better than by simply repeating today's.

It uses real public data and needs no API key: 593,407 station readings from November 2016 to December 2026.

<!-- Screenshot: open dashboard/index.html, save one as docs/screenshot.jpg, then remove this comment's first and last line.
![Dashboard for Hanoi](docs/screenshot.jpg)
-->

## What it does

- **Loads incrementally.** It compares each file's ETag with a manifest, so a run downloads only new files and files the publisher has corrected. A full build took 1 min 49 s for 14,813 files on my test machine; a repeat run with nothing new took 9 s.
- **Checks the data.** Error codes, stuck sensors, impossible values, isolated spikes and a sensor that changed address are flagged, not silently deleted.
- **Transforms in SQL.** DuckDB turns raw readings into hourly, daily and monthly tables.
- **Forecasts the next day** and compares the result with three baselines, using only past data for training.
- **Builds a dashboard** as a static page, with no server and no JavaScript libraries.

## How it fits together

```mermaid
flowchart LR
  A[OpenAQ archive<br>station readings, CSV] --> R
  B[Open-Meteo open data<br>CAMS and ERA5 models] --> R
  R[(DuckDB<br>raw tables + manifest)] --> H[hourly<br>quality checks]
  H --> D[daily<br>18+ valid hours]
  D --> F[forecast and backtest]
  D --> E[dashboard/data.js<br>reports/*.json]
  F --> E
```

| Path | Purpose |
|---|---|
| `config/sources.toml` | Stations and cities |
| `src/vnair/ingest_*.py`, `s3.py`, `db.py` | Download, manifest, atomic loading |
| `src/vnair/sql/` | Transformations |
| `src/vnair/transform.py` | Runs the SQL, then eight checks that stop the pipeline if they fail |
| `src/vnair/forecast.py` | Features, models, backtest |
| `dashboard/` | The page |
| `reports/` | Results of the last run, the source of the numbers below |

## Measured or modelled?

| Data | Type | Used for |
|---|---|---|
| OpenAQ archive | **Measured** at stations | Everything about real air quality |
| CAMS global (0.4° grid, about 44 km) | **Modelled** | Comparison with stations, and cities where I have no station |
| ERA5 (0.25° grid) | **Modelled** (reanalysis) | Weather inputs for the forecast experiment |

## Findings

**1. Hanoi's winter is about 2.5 times dirtier than its summer.** The US Embassy monitor averages 66 to 68 µg/m³ in December and January, and 23 to 31 in June to August. Over 2,086 valid days, 95% were above the WHO 24-hour guideline (15 µg/m³) and 31% above Vietnam's own limit (50 µg/m³).

**2. Ho Chi Minh City is cleaner but still over the WHO guideline on most days:** 82% of 1,808 valid days at the US Consulate, and 3% above Vietnam's limit. Its worst hour is around 7 in the morning; Hanoi's is around 7 in the evening.

**3. Bad data can look like a disaster.** The HCMC consulate monitor wrote `985` when it failed. If only negative values were removed, its 2022 mean would be 135 µg/m³. After the checks it is 24.

**4. The global model is a weak substitute for a station.** Against the median of local stations, its daily correlation is 0.62 in Hanoi (734 days) and 0.28 in HCMC (657 days, one sensor). It averages 28% higher than the local stations in Hanoi.

**5. Stations disagree on level, but agree on timing.** On 343 shared days, the local Hanoi stations averaged 32 µg/m³ and the US Embassy 47, with a correlation of 0.91. So finding 4 depends on which instrument is taken as the truth: against the embassy, the model's average is almost the same (56 and 56, on 98 days).

## Can tomorrow be forecast?

Yes, modestly. The test trains on all earlier years and predicts the next one, from 2019 on. "Less error" is relative to assuming tomorrow equals today; the brackets are 95% intervals.

| Method | Hanoi MAE | Less error | HCMC MAE | Less error |
|---|---|---|---|---|
| Tomorrow equals today (baseline) | 13.0 | – | 5.4 | – |
| Mean of the last 7 days (baseline) | 16.1 | -24% | 6.2 | -14% |
| Usual level for the month (baseline) | 17.5 | -35% | 7.9 | -46% |
| **Ridge, PM2.5 history** | **10.7** | **18%** [14, 21] | **4.8** | **12%** [8, 17] |
| Boosted trees, PM2.5 history | 11.4 | 12% [8, 16] | 5.2 | 3% [-1, 8] |
| Ridge + today's weather | 10.1 | 22% [18, 25] | 4.7 | 13% [8, 17] |
| Ridge + tomorrow's actual weather | 8.6 | 34% [30, 38] | 4.4 | 19% [15, 23] |

MAE is in µg/m³, over 1,414 days in Hanoi and 1,131 in HCMC.

- The simple linear model beat boosted trees. In HCMC the trees were not clearly better than the baseline.
- The last row cannot be used live, because it is given the real weather of the day being predicted. It shows how much a perfect weather forecast could add.
- The dashboard uses the history-only ridge model, because ERA5 is published about five days late.

**A second test on unseen sensors.** Trained only on the US monitors, the ridge model was applied to six other sensors from May 2025 on. It had 10% to 22% less error than the baseline at each of them, although at one (Luu Quang Vu) the interval almost reaches zero. The 80% ranges contained the real value on 78% to 84% of days.

## Limitations

- Station coverage is uneven. The HCMC consulate has no valid data after July 2023, the embassy series ends in April 2025, and the current HCMC value comes from one community sensor.
- The set of Hanoi stations changes over time, so differences between years are not evidence of a trend.
- The archive is about three days behind. The forecast shows the method; it is not a public warning.
- I chose ridge after seeing the backtest, so its backtest score may be slightly flattering. The test on unseen sensors is the independent check.
- The quality thresholds (for example, 8 equal hours means stuck) are my own choices, made after looking at the data.
- The six-city chart shows model output only. Given finding 4, treat it as a rough picture.

## Run it

Needs Python 3.12 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows; on macOS or Linux: source .venv/bin/activate
pip install -e ".[dev]"

vnair run                       # download, transform, forecast, build the dashboard
pytest                          # tests, no network needed
```

Then open `dashboard/index.html`. It already contains the last run's results, so it also opens without running anything. Single steps: `vnair ingest`, `transform`, `forecast`, `export`.

`.github/workflows/ci.yml` runs the linter and tests. `daily.yml` refreshes the data each morning and publishes the dashboard to GitHub Pages, once Pages is set to "GitHub Actions" in the repository settings.

## Data credits

- [OpenAQ](https://openaq.org), accessed on 29 December 2026 from <https://registry.opendata.aws/openaq>. Licences vary by provider, so raw readings are not included in this repository, only daily and monthly summaries.
- [Open-Meteo](https://open-meteo.com) Weather API Database, accessed on 29 December 2026 from <https://registry.opendata.aws/open-meteo>, CC BY 4.0. It contains modified Copernicus Atmosphere Monitoring Service (CAMS) and Copernicus Climate Change Service (ERA5) information.
- Limits: WHO air quality guidelines (2021) and QCVN 05:2023/BTNMT, whose 24-hour limit dropped from 50 to 45 µg/m³ on 1 January 2026.

Code is under the [MIT licence](LICENSE).
