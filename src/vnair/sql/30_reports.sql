-- Tables behind the dashboard and the findings in the README.

-- Vietnam's 24-hour PM2.5 limit (QCVN 05:2023/BTNMT) fell from 50 to 45 on 2026-01-01.
CREATE OR REPLACE MACRO vn_limit(day) AS CASE WHEN day >= DATE '2026-01-01' THEN 45 ELSE 50 END;

CREATE OR REPLACE TABLE report_month AS
SELECT city, source, year(day) AS year, month(day) AS month, avg(pm25) AS pm25, count(*) AS days
FROM city_day
GROUP BY ALL
HAVING count(*) >= 15;

-- Average of the 12 monthly means, so a year with gaps in winter does not look cleaner.
CREATE OR REPLACE TABLE report_year AS
SELECT city, source, year, avg(pm25) AS pm25, sum(days) AS days
FROM report_month
GROUP BY ALL
HAVING count(*) = 12;

CREATE OR REPLACE TABLE report_season AS
SELECT city, month, avg(pm25) AS pm25, count(*) AS years
FROM report_month
WHERE source = 'reference'
GROUP BY ALL;

CREATE OR REPLACE TABLE report_hour AS
SELECT
    s.city,
    CASE WHEN month(local_hour) IN (11, 12, 1, 2, 3, 4) THEN 'Nov-Apr' ELSE 'May-Oct' END
        AS season,
    hour(local_hour) AS hour,
    avg(pm25) AS pm25
FROM hourly
JOIN dim_station s USING (location_id)
WHERE s.kind = 'reference' AND pm25 IS NOT NULL
GROUP BY ALL;

CREATE OR REPLACE TABLE report_exceed AS
SELECT
    city,
    source,
    count(*) AS days,
    min(day) AS first_day,
    max(day) AS last_day,
    avg(CAST(pm25 > 15 AS INT)) AS over_who,
    avg(CAST(pm25 > vn_limit(day) AS INT)) AS over_vn
FROM city_day
GROUP BY ALL;

CREATE OR REPLACE TABLE report_model AS
SELECT
    c.city,
    c.source,
    count(*) AS days,
    min(day) AS first_day,
    max(day) AS last_day,
    avg(m.pm25) AS model_mean,
    avg(c.pm25) AS measured_mean,
    corr(m.pm25, c.pm25) AS correlation,
    avg(abs(m.pm25 - c.pm25)) AS mean_abs_error
FROM model_day m
JOIN city_day c USING (city, day)
GROUP BY ALL;

-- Do the US monitor and the local stations agree on the days they share?
CREATE OR REPLACE TABLE report_agreement AS
SELECT
    city,
    count(*) AS days,
    avg(r.pm25) AS reference_mean,
    avg(l.pm25) AS local_mean,
    corr(r.pm25, l.pm25) AS correlation
FROM city_day r
JOIN city_day l USING (city, day)
WHERE r.source = 'reference' AND l.source = 'local'
GROUP BY ALL;

-- Yearly mean if only negative values were dropped, against the mean after all checks.
CREATE OR REPLACE TABLE report_cleaning AS
SELECT city, year, naive_mean, clean_mean, rejected_hours
FROM (
    SELECT location_id, year(local_hour) AS year, avg(value) FILTER (value >= 0) AS naive_mean
    FROM reading_checked GROUP BY ALL
)
JOIN (
    SELECT location_id, year(local_hour) AS year, avg(pm25) AS clean_mean,
           avg(CAST(issue IS NOT NULL AS INT)) AS rejected_hours
    FROM hourly GROUP BY ALL
) USING (location_id, year)
JOIN dim_station USING (location_id)
WHERE kind = 'reference';

-- How a station reads next to the others on the same days: 0.2 means 20% higher. Plain averages
-- would not be comparable, because the stations were active in different months.
CREATE OR REPLACE TABLE report_station AS
WITH usable_day AS (
    SELECT c.city, c.kind, location_id, d.day, d.pm25
    FROM station_day d
    JOIN station_coverage c USING (location_id)
    WHERE c.usable
),
compared AS (
    SELECT a.location_id, a.pm25 / median(b.pm25) AS ratio
    FROM usable_day a
    JOIN usable_day b ON b.city = a.city AND b.day = a.day AND b.location_id <> a.location_id
    WHERE b.kind <> 'reference'
    GROUP BY a.location_id, a.day, a.pm25
    HAVING count(*) >= 2
)
SELECT location_id, count(*) AS shared_days, median(ratio) - 1 AS difference
FROM compared
GROUP BY ALL
HAVING count(*) >= 60;

-- When each station was reporting.
CREATE OR REPLACE TABLE report_station_month AS
SELECT location_id, CAST(date_trunc('month', day) AS DATE) AS month, count(*) AS days
FROM station_day
GROUP BY ALL;

-- The six cities in the model, over the last 12 complete months.
CREATE OR REPLACE TABLE report_city_model AS
SELECT city, avg(pm25) AS pm25, min(day) AS first_day, max(day) AS last_day
FROM model_day, (SELECT date_trunc('month', max(day)) AS month_start FROM station_day)
WHERE day >= month_start - INTERVAL 12 MONTH AND day < month_start
GROUP BY ALL;
