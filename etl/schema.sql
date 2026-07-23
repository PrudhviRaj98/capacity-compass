-- Capacity Compass read model.
--
-- The app never queries the raw CSVs. This schema is the analysis output:
-- every figure the API serves is precomputed here, so a request is a lookup
-- rather than a recomputation. The whole database rebuilds from the three
-- source extracts in a few seconds via `python -m etl.build_db`.

DROP TABLE IF EXISTS meta;
DROP TABLE IF EXISTS provider;
DROP TABLE IF EXISTS county;
DROP TABLE IF EXISTS supply_trend;
DROP TABLE IF EXISTS age_gap;
DROP TABLE IF EXISTS placement_flow;
DROP TABLE IF EXISTS winddown_evidence;

-- Build provenance and the figures the UI needs to caption itself honestly.
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- One row per licensed foster home, with derived engagement and triage.
CREATE TABLE provider (
    id_provider              INTEGER PRIMARY KEY,
    county                   TEXT    NOT NULL,
    license_start            TEXT    NOT NULL,   -- ISO-8601
    license_end              TEXT    NOT NULL,
    min_age                  INTEGER NOT NULL,
    max_age                  INTEGER NOT NULL,
    is_open                  INTEGER NOT NULL,   -- license still valid on the as-of date
    days_to_expiry           INTEGER,            -- NULL once the license has ended
    days_licensed_total      INTEGER NOT NULL,   -- source n_days_licensed (full span)
    days_licensed_observable INTEGER NOT NULL,   -- span clipped to the observation window
    days_active              INTEGER NOT NULL,   -- source n_days_active (union of placements)
    utilization              REAL,               -- days_active / days_licensed_observable
    engagement_recent        REAL    NOT NULL,   -- occupied share, last 180 days
    engagement_previous      REAL    NOT NULL,   -- occupied share, the 180 days before
    engagement_change        REAL    NOT NULL,
    occupied_now             INTEGER NOT NULL,
    days_idle                INTEGER,            -- NULL if never placed
    engagement_label         TEXT    NOT NULL,
    children_now             INTEGER NOT NULL,
    placements_total         INTEGER NOT NULL,
    children_total           INTEGER NOT NULL,
    triage_tier              TEXT,               -- open homes only
    triage_reasons           TEXT    NOT NULL    -- JSON array of plain-language strings
);

CREATE INDEX idx_provider_county ON provider (county);
CREATE INDEX idx_provider_open   ON provider (is_open, triage_tier);
CREATE INDEX idx_provider_expiry ON provider (is_open, days_to_expiry);

-- One row per county, plus a single 'Illinois' row holding statewide totals.
CREATE TABLE county (
    name                    TEXT PRIMARY KEY,
    is_statewide            INTEGER NOT NULL DEFAULT 0,
    open_homes              INTEGER NOT NULL,
    closed_homes            INTEGER NOT NULL,
    homes_ever              INTEGER NOT NULL,
    peak_homes              INTEGER NOT NULL,
    peak_month              TEXT,
    change_from_peak_pct    REAL,
    new_licenses_12m        INTEGER NOT NULL,
    exits_12m               INTEGER NOT NULL,
    net_change_12m          INTEGER NOT NULL,
    children_in_care        INTEGER NOT NULL,
    children_ever           INTEGER NOT NULL,
    children_per_open_home  REAL,
    fh_placements           INTEGER NOT NULL,
    in_county_rate          REAL,               -- share of this county's foster-home
                                                -- placements that stayed in county
    median_utilization      REAL,
    act_now_homes           INTEGER NOT NULL,
    expiring_90d            INTEGER NOT NULL,
    teen_homes              INTEGER NOT NULL,   -- open homes accepting a 15-year-old
    teens_in_care           INTEGER NOT NULL    -- children in care aged 13-17
);

-- Month-end licensed-home counts, statewide and per county.
CREATE TABLE supply_trend (
    scope        TEXT    NOT NULL,   -- county name, or 'Illinois'
    month        TEXT    NOT NULL,   -- YYYY-MM
    active_homes INTEGER NOT NULL,
    new_licenses INTEGER NOT NULL,
    exits        INTEGER NOT NULL,
    PRIMARY KEY (scope, month)
);

-- Demand and supply by single year of age.
CREATE TABLE age_gap (
    scope            TEXT    NOT NULL,   -- county name, or 'Illinois'
    age              INTEGER NOT NULL,
    children_in_care INTEGER NOT NULL,
    homes_accepting  INTEGER NOT NULL,
    PRIMARY KEY (scope, age)
);

-- Where children from each county are actually placed (foster homes only).
CREATE TABLE placement_flow (
    removal_county   TEXT    NOT NULL,
    placement_county TEXT    NOT NULL,
    placements       INTEGER NOT NULL,
    children         INTEGER NOT NULL,
    PRIMARY KEY (removal_county, placement_county)
);

-- Evidence that homes disengage before they exit. Backs the triage rules.
CREATE TABLE winddown_evidence (
    cohort            TEXT    NOT NULL PRIMARY KEY,
    homes             INTEGER NOT NULL,
    baseline_occupancy REAL   NOT NULL,   -- occupied share, 12-6 months before the endpoint
    final_occupancy   REAL    NOT NULL,   -- occupied share, final 6 months
    change            REAL    NOT NULL,
    share_fully_idle  REAL    NOT NULL    -- share with zero occupied days in the final 6 months
);
