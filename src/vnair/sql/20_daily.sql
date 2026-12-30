-- A daily mean needs at least 18 of 24 valid hours (75%).
CREATE OR REPLACE TABLE station_day AS
SELECT
    location_id,
    CAST(local_hour AS DATE) AS day,
    avg(pm25) AS pm25,
    -- Mean of the last six hours: what the air was like as the day ended.
    avg(pm25) FILTER (hour(local_hour) >= 18) AS pm25_evening,
    count(pm25) AS valid_hours
FROM hourly
GROUP BY ALL
HAVING count(pm25) >= 18;

CREATE OR REPLACE TABLE station_coverage AS
SELECT
    s.*,
    p.lat,
    p.lon,
    min(d.day) AS first_day,
    max(d.day) AS last_day,
    count(d.day) AS valid_days,
    count(d.day) >= 90 AS usable
FROM dim_station s
LEFT JOIN (
    -- A sensor that moved is shown at its newest position.
    SELECT location_id, arg_max(lat, measured_at) AS lat, arg_max(lon, measured_at) AS lon
    FROM raw_measurement
    GROUP BY ALL
) p USING (location_id)
LEFT JOIN station_day d USING (location_id)
GROUP BY ALL;

-- City value from the Hanoi network and community sensors. The median limits the effect
-- of one faulty or badly placed station. The US monitors stay separate as `reference`.
CREATE OR REPLACE TABLE city_day AS
SELECT
    c.city,
    CASE WHEN c.kind = 'reference' THEN 'reference' ELSE 'local' END AS source,
    d.day,
    median(d.pm25) AS pm25,
    count(*) AS stations
FROM station_day d
JOIN station_coverage c USING (location_id)
WHERE c.usable
GROUP BY ALL;

-- Model values as local days. Only complete days, because a partial day is biased by hour.
CREATE OR REPLACE TABLE model_day AS
SELECT
    city,
    CAST(valid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' AS DATE) AS day,
    avg(value) AS pm25
FROM raw_grid
WHERE dataset = 'cams_global' AND variable = 'pm2_5'
GROUP BY ALL
HAVING count(*) = 24;

-- What each run said about the days after it. A 12:00 UTC run starts at 19:00 in Vietnam and is
-- published before the next morning, the first one on which it can be used.
CREATE OR REPLACE TABLE issued_day AS
SELECT
    city,
    CAST(run_at AT TIME ZONE 'Asia/Ho_Chi_Minh' AS DATE) + 1 AS morning,
    CAST(valid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' AS DATE) AS day,
    avg(value) AS pm25
FROM raw_forecast
GROUP BY ALL
HAVING count(*) = 24;

CREATE OR REPLACE TABLE weather_day AS
SELECT
    city,
    day,
    avg(t)              AS temperature,
    avg(td)             AS dew_point,
    sum(rain)           AS rain,
    avg(sqrt(u*u+v*v))  AS wind_speed,
    avg(u)              AS wind_u,
    avg(v)              AS wind_v
FROM (
    SELECT
        city,
        valid_at,
        CAST(valid_at AT TIME ZONE 'Asia/Ho_Chi_Minh' AS DATE) AS day,
        max(value) FILTER (variable = 'temperature_2m')       AS t,
        max(value) FILTER (variable = 'dew_point_2m')         AS td,
        max(value) FILTER (variable = 'precipitation')        AS rain,
        max(value) FILTER (variable = 'wind_u_component_10m') AS u,
        max(value) FILTER (variable = 'wind_v_component_10m') AS v
    FROM raw_grid
    WHERE dataset = 'copernicus_era5'
    GROUP BY ALL
)
GROUP BY ALL
HAVING count(*) = 24;
