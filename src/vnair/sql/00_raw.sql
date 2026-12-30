CREATE TABLE IF NOT EXISTS raw_file (
    source_key VARCHAR,
    version    VARCHAR NOT NULL,
    loaded_at  TIMESTAMPTZ NOT NULL
);

-- One row per PM2.5 reading, exactly as published. Nothing is cleaned here.
CREATE TABLE IF NOT EXISTS raw_measurement (
    location_id   INTEGER,
    location_name VARCHAR,
    measured_at   TIMESTAMPTZ,
    lat           DOUBLE,
    lon           DOUBLE,
    units         VARCHAR,
    value         DOUBLE,
    source_key    VARCHAR
);

-- Model values read from the nearest grid cell to each city.
CREATE TABLE IF NOT EXISTS raw_grid (
    dataset    VARCHAR,
    variable   VARCHAR,
    city       VARCHAR,
    valid_at   TIMESTAMPTZ,
    value      DOUBLE,
    source_key VARCHAR
);

-- CAMS forecasts as they were issued. raw_grid keeps only the newest value for each hour, so it
-- cannot tell what was known on an earlier morning.
CREATE TABLE IF NOT EXISTS raw_forecast (
    city       VARCHAR,
    run_at     TIMESTAMPTZ,
    valid_at   TIMESTAMPTZ,
    value      DOUBLE,
    source_key VARCHAR
);
