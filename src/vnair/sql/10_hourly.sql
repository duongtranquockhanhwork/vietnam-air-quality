-- Raw readings -> one checked value per station and local hour.

-- Step 1: judge each reading on its own.
-- Sentinels are codes the monitors write when they have no value: -999, -9999, and 985,
-- which the HCMC consulate monitor repeated for weeks while it was failing.
CREATE OR REPLACE TABLE reading_checked AS
SELECT
    r.location_id,
    -- Timestamps mark the END of the averaging hour, so 01:00 belongs to hour 00.
    date_trunc('hour', r.measured_at - INTERVAL 1 SECOND) AT TIME ZONE 'Asia/Ho_Chi_Minh'
        AS local_hour,
    r.value,
    CASE
        WHEN CAST(r.measured_at AS DATE) < s.valid_from THEN 'before_move'
        WHEN r.value IN (-999, -9999, 985)              THEN 'sentinel'
        WHEN r.value < -10 OR r.value > 900             THEN 'out_of_range'
    END AS issue
FROM (SELECT DISTINCT location_id, measured_at, value FROM raw_measurement) r
JOIN dim_station s USING (location_id);

-- Step 2: average to hours. Low-cost sensors report every few minutes, the others hourly.
CREATE OR REPLACE TEMP TABLE hourly_mean AS
SELECT
    location_id,
    local_hour,
    avg(value) FILTER (issue IS NULL) AS value,
    any_value(issue) AS reading_issue
FROM reading_checked
GROUP BY ALL;

-- Step 3: judge each hour against its neighbours.
CREATE OR REPLACE TABLE hourly AS
WITH valid AS (
    SELECT location_id, local_hour, value FROM hourly_mean WHERE value IS NOT NULL
),
neighbours AS (
    SELECT
        *,
        lag(value)  OVER w AS previous,
        lead(value) OVER w AS following,
        lag(local_hour)  OVER w AS previous_hour,
        lead(local_hour) OVER w AS following_hour
    FROM valid
    WINDOW w AS (PARTITION BY location_id ORDER BY local_hour)
),
runs AS (
    -- A new run starts whenever the value changes or an hour is missing.
    SELECT
        *,
        sum(CASE WHEN value = previous AND previous_hour = local_hour - INTERVAL 1 HOUR
                 THEN 0 ELSE 1 END)
            OVER (PARTITION BY location_id ORDER BY local_hour) AS run_id
    FROM neighbours
),
judged AS (
    SELECT
        location_id,
        local_hour,
        value,
        CASE
            WHEN count(*) OVER (PARTITION BY location_id, run_id) >= 8 THEN 'stuck'
            WHEN value > 250
                 AND value > 4 * greatest(previous, following)
                 AND previous_hour  = local_hour - INTERVAL 1 HOUR
                 AND following_hour = local_hour + INTERVAL 1 HOUR THEN 'spike'
        END AS issue
    FROM runs
)
-- Small negatives are normal instrument noise near zero, so they are kept and floored at 0.
-- greatest(NULL, 0) is 0 in DuckDB, so hours without a value must not reach it: they would
-- turn into very clean air.
SELECT
    m.location_id,
    m.local_hour,
    CASE WHEN j.issue IS NULL AND m.value IS NOT NULL THEN greatest(m.value, 0) END AS pm25,
    CASE WHEN m.value IS NULL THEN m.reading_issue ELSE j.issue END AS issue
FROM hourly_mean m
LEFT JOIN judged j USING (location_id, local_hour);

-- Step 4: judge whole station days against the other stations in the city. A failing sensor can
-- keep reporting almost clean air, which looks normal until it is seen next to its neighbours.
-- Only low days are rejected: a high one can be a real local source, such as burning straw.
CREATE OR REPLACE TEMP TABLE low_day AS
WITH day_mean AS (
    SELECT s.city, h.location_id, CAST(h.local_hour AS DATE) AS day, avg(h.pm25) AS pm25
    FROM hourly h
    JOIN dim_station s USING (location_id)
    GROUP BY ALL
    HAVING count(h.pm25) >= 18
)
SELECT a.location_id, a.day
FROM day_mean a
JOIN day_mean b ON b.city = a.city AND b.day = a.day AND b.location_id <> a.location_id
GROUP BY a.location_id, a.day, a.pm25
HAVING count(*) >= 2 AND median(b.pm25) > 20 AND a.pm25 < median(b.pm25) / 3;

UPDATE hourly
SET pm25 = NULL, issue = 'below_others'
FROM low_day
WHERE hourly.location_id = low_day.location_id
  AND CAST(hourly.local_hour AS DATE) = low_day.day
  AND hourly.pm25 IS NOT NULL;
