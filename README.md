# Vietnam air quality

[![CI](https://github.com/duongtranquockhanhwork/vietnam-air-quality/actions/workflows/ci.yml/badge.svg)](https://github.com/duongtranquockhanhwork/vietnam-air-quality/actions/workflows/ci.yml)
[![Daily update](https://github.com/duongtranquockhanhwork/vietnam-air-quality/actions/workflows/daily.yml/badge.svg)](https://github.com/duongtranquockhanhwork/vietnam-air-quality/actions/workflows/daily.yml)

How dusty is the air in Hanoi and Ho Chi Minh City today? Public station readings come out three days late, so this project collects them, rejects the faulty ones, and combines the rest with a global air quality model to estimate today and the next three days.

It uses real public data and needs no API key: 593,507 station readings from November 2016 to December 2026. The result is a dashboard in Vietnamese and English.

<!-- Screenshot: open dashboard/index.html, save one as docs/screenshot.jpg, then remove this comment's first and last line.
![Dashboard for Hanoi](docs/screenshot.jpg)
-->

## What it does

- **Loads incrementally.** It compares each file's ETag with a manifest, so a run downloads only new files and files the publisher has corrected. A full build took 1 min 41 s for 14,917 files on my test machine; a repeat run with nothing new took 8 s.
- **Checks the data.** Error codes, stuck sensors, impossible values, isolated spikes, a sensor that changed address, and stations that read far below all the others are flagged, not silently deleted.
- **Transforms in SQL.** DuckDB turns raw readings into hourly, daily and monthly tables.
- **Estimates today and three days ahead**, with an 80% range, and checks itself by replaying past mornings with only what was known on each one.
- **Builds a dashboard** as a static page, with no server and no JavaScript libraries. It works on a phone, in light and dark, and by keyboard.

## How it fits together

```mermaid
flowchart LR
  A[OpenAQ archive<br>station readings, CSV] --> R
  B[Open-Meteo open data<br>CAMS runs and ERA5 weather] --> R
  R[(DuckDB<br>raw tables + manifest)] --> H[hourly<br>quality checks]
  H --> D[daily<br>18+ valid hours]
  D --> F[estimates, replay<br>and backtest]
  D --> E[dashboard/data.js<br>reports/*.json]
  F --> E
```

| Path | Purpose |
|---|---|
| `config/sources.toml` | Stations and cities |
| `src/vnair/ingest_*.py`, `s3.py`, `db.py` | Download, manifest, atomic loading |
| `src/vnair/sql/` | Transformations |
| `src/vnair/transform.py` | Runs the SQL, then eight checks that stop the pipeline if they fail |
| `src/vnair/outlook.py` | Estimates for the page, and the replay that scores them |
| `src/vnair/forecast.py` | Experiment: tomorrow from past readings alone |
| `dashboard/` | The page: one script per section, drawing helpers in `charts.js`, all texts in `i18n.js` |
| `scripts/build_basemap.py` | Rivers, lakes and the city limit behind the station map |
| `reports/` | Results of the last run, the source of the numbers below |

## Measured or modelled?

| Data | Type | Used for |
|---|---|---|
| OpenAQ archive | **Measured** at stations | Everything about real air quality |
| CAMS global (0.4° grid, about 44 km) | **Modelled** | Estimates for days without readings, comparison with stations, and cities where I have no station |
| ERA5 (0.25° grid) | **Modelled** (reanalysis) | Weather inputs for the forecast experiment |

## Findings

**1. Hanoi's winter is about 2.5 times dirtier than its summer.** The US Embassy monitor averages 66 to 68 µg/m³ in December and January, and 23 to 31 in June to August. Over 2,086 valid days, 95% were above the WHO 24-hour guideline (15 µg/m³) and 31% above Vietnam's own limit (50 µg/m³).

**2. Ho Chi Minh City is cleaner but still over the WHO guideline on most days:** 82% of 1,808 valid days at the US Consulate, and 3% above Vietnam's limit. Its worst hour is around 7 in the morning; Hanoi's is around 7 in the evening.

**3. Bad data can look like a disaster.** The HCMC consulate monitor wrote `985` when it failed. If only negative values were removed, its 2022 mean would be 135 µg/m³. After the checks it is 24. The opposite also happens: two Hanoi stations read about 8 µg/m³ for days on end while the others were between 30 and 100. That is within the possible range, so it only shows up when stations are compared with each other.

**4. The global model is a weak substitute for a station.** Against the median of local stations, its daily correlation is 0.62 in Hanoi (735 days) and 0.28 in HCMC (658 days, one sensor). It averages 28% higher than the local stations in Hanoi.

**5. Stations disagree on level, but agree on timing.** On 343 shared days, the local Hanoi stations averaged 32 µg/m³ and the US Embassy 47, with a correlation of 0.91. So finding 4 depends on which instrument is taken as the truth: against the embassy, the model's average is almost the same (56 and 56, on 98 days).

**6. Where the station stands matters as much as the day.** Compared on the same days, Hanoi's stations range from 30% below the median of the others (Quang Phu Cau) to 87% above it (Thanh Xuan in Soc Son).

## Estimating today

On any morning the newest measured day is four days old. The CAMS model already covers the days since then, but it is biased. A ridge regression corrects it with five inputs: the last measured value, how far off CAMS was over the past week and month, and what CAMS says for the day and the day before.

To test it fairly, I replayed 28 September to 29 December 2026 morning by morning. Each estimate uses only readings that were published by then, and the CAMS run as it was issued that morning, not the improved values that replace it later. Mean absolute error in µg/m³:

| Day being estimated | Hanoi: last measured day | CAMS alone | **Estimate** | HCMC: last measured day | CAMS alone | **Estimate** |
|---|---|---|---|---|---|---|
| Today | 19.5 | 9.8 | **8.1** | 9.9 | 6.1 | **5.0** |
| Tomorrow | 20.1 | 11.8 | **8.4** | 10.5 | 5.9 | **5.4** |
| In 2 days | 21.6 | 12.8 | **8.7** | 9.6 | 6.3 | **5.7** |
| In 3 days | 22.8 | 13.8 | **8.5** | 9.3 | 6.6 | **5.5** |

- Over a longer period (450 mornings since October 2025, same day only) the error is 52% lower than repeating the last measured day in Hanoi [44, 59] and 31% lower in HCMC [21, 39]. Most of those mornings are from before the archive of CAMS runs begins, so they use the merged CAMS values.
- The 80% range held the real value on 76% to 88% of days.
- In HCMC, CAMS alone is almost as good for tomorrow and later. The station corrections help much more in Hanoi.
- I compared about nine sets of inputs on the same period before choosing this one, so the scores may be slightly flattering.

## Can tomorrow be forecast without a global model?

Yes, modestly. This experiment came first, and it shows what past readings alone can do. The test trains on all earlier years and predicts the next one, from 2019 on. "Less error" is relative to assuming tomorrow equals today; the brackets are 95% intervals.

| Method | Hanoi MAE | Less error | HCMC MAE | Less error |
|---|---|---|---|---|
| Tomorrow equals today (baseline) | 13.0 | – | 5.4 | – |
| Mean of the last 7 days (baseline) | 16.1 | -24% | 6.2 | -14% |
| Usual level for the month (baseline) | 17.5 | -35% | 7.9 | -46% |
| **Ridge, PM2.5 history** | **10.7** | **18%** [14, 21] | **4.8** | **12%** [8, 17] |
| Boosted trees, PM2.5 history | 11.4 | 12% [8, 16] | 5.2 | 4% [-1, 8] |
| Ridge + today's weather | 10.1 | 22% [18, 25] | 4.7 | 13% [8, 17] |
| Ridge + tomorrow's actual weather | 8.6 | 34% [30, 38] | 4.4 | 19% [15, 23] |

MAE is in µg/m³, over 1,414 days in Hanoi and 1,131 in HCMC.

- The simple linear model beat boosted trees. In HCMC the trees were not clearly better than the baseline.
- The last row cannot be used live, because it is given the real weather of the day being predicted. It shows how much a perfect weather forecast could add.

**A second test on unseen sensors.** Trained only on the US monitors, the ridge model was applied to six other sensors from May 2025 on. It had 12% to 22% less error than the baseline at each of them, although at one (Luu Quang Vu) the interval almost reaches zero. The 80% ranges contained the real value on 78% to 84% of days.

## Limitations

- Station coverage is uneven. The HCMC consulate has no valid data after July 2023, the embassy series ends in April 2025, and the current HCMC value comes from one community sensor.
- The set of Hanoi stations changes over time, so differences between years are not evidence of a trend.
- The numbers for today and later are estimates by a student project, not an official warning. They describe the average of the stations in the archive, not every street.
- The replay covers three months, all in autumn and early winter, because the archive of CAMS runs starts in late September 2026. Each daily update adds a day to it.
- I chose ridge after seeing the backtest, so its backtest score may be slightly flattering. The test on unseen sensors is the independent check.
- The quality thresholds (for example, 8 equal hours means stuck, and a third of the other stations means faulty) are my own choices, made after looking at the data.
- The six-city chart shows model output only. Given finding 4, treat it as a rough picture.

## Run it

Needs Python 3.11 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows; on macOS or Linux: source .venv/bin/activate
pip install -e ".[dev]"

vnair run                       # download, transform, forecast, build the dashboard
pytest                          # tests, no network needed
```

Then open `dashboard/index.html`. It already contains the last run's results, so it also opens without running anything. Single steps: `vnair ingest`, `transform`, `forecast`, `export`.

The tests also open the dashboard in a browser if Playwright is installed: `pip install -e ".[page]"`, then `playwright install chromium`.

`.github/workflows/ci.yml` runs the linter and all tests. `daily.yml` refreshes the data each morning and publishes the dashboard to GitHub Pages, once Pages is set to "GitHub Actions" in the repository settings.

## Data credits

- [OpenAQ](https://openaq.org), accessed on 30 December 2026 from <https://registry.opendata.aws/openaq>. Licences vary by provider, so raw readings are not included in this repository, only daily and monthly summaries.
- [Open-Meteo](https://open-meteo.com) Weather API Database, accessed on 30 December 2026 from <https://registry.opendata.aws/open-meteo>, CC BY 4.0. It contains modified Copernicus Atmosphere Monitoring Service (CAMS) and Copernicus Climate Change Service (ERA5) information.
- Map: © OpenStreetMap contributors and Overture Maps Foundation. `dashboard/basemap.js` is available under the [ODbL](https://opendatacommons.org/licenses/odbl/1-0/).
- Air quality levels: VN_AQI steps for PM2.5, Decision 1459/QĐ-TCMT (2019).
- Limits: WHO air quality guidelines (2021) and QCVN 05:2023/BTNMT, whose 24-hour limit dropped from 50 to 45 µg/m³ on 1 January 2026.

Code is under the [MIT licence](LICENSE).
