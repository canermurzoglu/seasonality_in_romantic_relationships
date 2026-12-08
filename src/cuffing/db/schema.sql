-- cuffing DuckDB schema (version 3). Idempotent: safe to apply to an existing database.
-- Upgrades of older databases are handled by cuffing.db.connection.MIGRATIONS.

CREATE TABLE IF NOT EXISTS schema_meta (
    version     INTEGER NOT NULL,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT current_timestamp
);

-- Every successful API response, exactly as received. Append-only: rows are never updated or
-- deleted (enforced by cuffing.db.connection, which exposes inserts only). request_hash covers
-- backend + exact API params + repeat_index, so each repeat pull has its own hash and resuming
-- a pull plan skips hashes already present.
CREATE TABLE IF NOT EXISTS raw_pulls (
    pull_id       UUID PRIMARY KEY,
    request_hash  VARCHAR NOT NULL UNIQUE,
    backend       VARCHAR NOT NULL,
    params        JSON NOT NULL,
    repeat_index  INTEGER NOT NULL,
    pulled_at     TIMESTAMPTZ NOT NULL,
    status        VARCHAR NOT NULL,          -- ok | empty
    payload       JSON
);

-- The pull plan: every request the pipeline intends to make. An item is done when its
-- request_hash exists in raw_pulls.
CREATE TABLE IF NOT EXISTS pull_plan (
    request_hash   VARCHAR PRIMARY KEY,
    purpose        VARCHAR NOT NULL,         -- resolution | primary | bridge | keyword_compare | repeat_test | repeat
    backend        VARCHAR NOT NULL,
    method         VARCHAR NOT NULL,         -- graph | topTopics
    country        VARCHAR NOT NULL,
    topic_ids      VARCHAR[] NOT NULL,       -- aligned with terms
    terms          VARCHAR[] NOT NULL,
    params         JSON NOT NULL,
    repeat_index   INTEGER NOT NULL,
    scheduled_day  INTEGER NOT NULL,         -- day offset from the plan's day 0
    created_at     TIMESTAMPTZ NOT NULL DEFAULT current_timestamp
);

-- Parsed weekly values, one row per (country, topic, week) per pull, trimmed to the window.
CREATE TABLE IF NOT EXISTS series (
    country   VARCHAR NOT NULL,
    topic     VARCHAR NOT NULL,
    week      DATE NOT NULL,                 -- week start date (Sunday)
    value     DOUBLE,
    pull_id   UUID NOT NULL REFERENCES raw_pulls (pull_id),
    group_id  VARCHAR,                       -- request group (bridges: topics pulled with the anchor)
    kind      VARCHAR,                       -- primary | bridge | keyword_compare | repeat_test | repeat
    term      VARCHAR,                       -- the term sent to the API (MID or keyword expression)
    PRIMARY KEY (country, topic, week, pull_id)
);

-- Aggregates across repeat pulls of the primary series, rebuilt by `cuffing aggregate`.
CREATE TABLE IF NOT EXISTS series_agg (
    country         VARCHAR NOT NULL,
    topic           VARCHAR NOT NULL,
    week            DATE NOT NULL,
    mean            DOUBLE,
    sd              DOUBLE,
    cv              DOUBLE,
    n_pulls         INTEGER NOT NULL,
    rescaled_mean   DOUBLE,                  -- % of the anchor's mean volume (via bridge pulls)
    seasonal_index  DOUBLE,                  -- value / centered rolling 52-week mean
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY (country, topic, week)
);

-- Series-level quality flags (zero_share, mean_cv, distinct_values, low_google_share, ...).
CREATE TABLE IF NOT EXISTS flags (
    country     VARCHAR NOT NULL,
    topic       VARCHAR NOT NULL,
    flag        VARCHAR NOT NULL,
    value       DOUBLE,
    threshold   DOUBLE,
    details     VARCHAR,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY (country, topic, flag)
);

-- Weather points and population-weighted centroid per country (point_rank 0 = centroid).
CREATE TABLE IF NOT EXISTS country_geography (
    country     VARCHAR NOT NULL,
    point_rank  INTEGER NOT NULL,
    name        VARCHAR NOT NULL,
    lat         DOUBLE NOT NULL,
    lon         DOUBLE NOT NULL,
    population  BIGINT,
    weight      DOUBLE,                      -- share of the country's city population assigned to this point
    koppen      VARCHAR,
    timezone    VARCHAR,                     -- IANA zone of the largest city (for daylight)
    PRIMARY KEY (country, point_rank)
);

-- Population-weighted weekly weather and 1991-2020 climatology per country.
CREATE TABLE IF NOT EXISTS weather_weekly (
    country      VARCHAR NOT NULL,
    week         DATE NOT NULL,
    temp_mean    DOUBLE,                     -- deg C, mean of daily means
    precip_sum   DOUBLE,                     -- mm per week
    temp_clim    DOUBLE,
    precip_clim  DOUBLE,
    temp_anom    DOUBLE,
    precip_anom  DOUBLE,
    PRIMARY KEY (country, week)
);

CREATE TABLE IF NOT EXISTS daylight_weekly (
    country         VARCHAR NOT NULL,
    week            DATE NOT NULL,
    daylight_hours  DOUBLE NOT NULL,         -- mean over the 7 days, at the population centroid
    PRIMARY KEY (country, week)
);

-- Long-format weekly calendar covariates (event shares, dummies, public-holiday counts).
CREATE TABLE IF NOT EXISTS calendar_weekly (
    country   VARCHAR NOT NULL,
    week      DATE NOT NULL,
    variable  VARCHAR NOT NULL,
    value     DOUBLE,              -- NULL where the source has no data (OxCGRT after 2022)
    PRIMARY KEY (country, week, variable)
);

-- Phase 2 (pre-registration in docs/preregistration.md): one row per usable series.
CREATE TABLE IF NOT EXISTS seasonality (
    country           VARCHAR NOT NULL,
    topic             VARCHAR NOT NULL,
    family            VARCHAR NOT NULL,
    fs                DOUBLE,              -- seasonal strength (STL on log1p, period 52)
    fs_lo             DOUBLE,              -- 95% block-bootstrap interval (relationship, controls)
    fs_hi             DOUBLE,
    peak_week         INTEGER,             -- ISO week of the seasonal-profile maximum
    trough_week       INTEGER,
    amplitude         DOUBLE,              -- max - min of the profile, log scale
    peak_trough_ratio DOUBLE,
    ls_period         DOUBLE,              -- Lomb-Scargle dominant period, weeks
    ls_label          VARCHAR,
    -- primary test (amendment 1): log amplitude vs placebo null + year-shift noise guard
    z                 DOUBLE,              -- log amplitude vs country placebos
    p                 DOUBLE,              -- empirical, pooled placebo null
    q                 DOUBLE,              -- BH within relationship or control family
    sig               BOOLEAN,             -- q <= 0.05 and q_noise <= 0.05
    n_null            INTEGER,
    z_s1              DOUBLE,              -- sensitivity S1: null without dictionary, calculator
    p_s1              DOUBLE,
    q_s1              DOUBLE,
    sig_s1            BOOLEAN,
    n_null_s1         INTEGER,
    placebo_p95       DOUBLE,              -- F_s, country placebo 95th percentile
    above_p95         BOOLEAN,
    log_amplitude     DOUBLE,
    p_noise           DOUBLE,
    q_noise           DOUBLE,
    z_fs              DOUBLE,
    p_fs              DOUBLE,
    q_fs              DOUBLE,
    sig_fs            BOOLEAN,
    n_null_fs         INTEGER,
    z_fs_s1           DOUBLE,
    p_fs_s1           DOUBLE,
    q_fs_s1           DOUBLE,
    sig_fs_s1         BOOLEAN,
    n_null_fs_s1      INTEGER,
    amp_placebo_p95   DOUBLE,
    amp_above_p95     BOOLEAN,   -- *_fs: secondary F_s test (original B3)
    PRIMARY KEY (country, topic)
);

CREATE TABLE IF NOT EXISTS seasonal_profile (
    country   VARCHAR NOT NULL,
    topic     VARCHAR NOT NULL,
    iso_week  INTEGER NOT NULL,
    value     DOUBLE,
    PRIMARY KEY (country, topic, iso_week)
);

CREATE TABLE IF NOT EXISTS stl_components (
    country   VARCHAR NOT NULL,
    topic     VARCHAR NOT NULL,
    week      DATE NOT NULL,
    trend     DOUBLE,
    seasonal  DOUBLE,
    resid     DOUBLE,
    PRIMARY KEY (country, topic, week)
);
