-- AquaWatch operational store (build guide C1).
-- Readings are what a utility would send; leak labels are NOT stored here
-- (they exist only in simulated data, for evaluation).

CREATE TABLE readings (
    zone          TEXT NOT NULL,
    ts            TEXT NOT NULL,          -- 'YYYY-MM-DD HH:MM:SS', local time, hourly
    flow          REAL NOT NULL,
    pressure      REAL NOT NULL,
    supply_on     INTEGER,                -- 1/0 when the schedule is known, NULL otherwise
    source        TEXT NOT NULL,          -- file or feed it came from
    ingested_at   TEXT NOT NULL,
    PRIMARY KEY (zone, ts)
);

CREATE TABLE dq_issues (
    id            INTEGER PRIMARY KEY,
    zone          TEXT NOT NULL,
    start_ts      TEXT NOT NULL,
    end_ts        TEXT NOT NULL,
    kind          TEXT NOT NULL,          -- 'gap' | 'flatline'
    detail        TEXT NOT NULL,
    source        TEXT NOT NULL,
    found_at      TEXT NOT NULL,
    UNIQUE (zone, start_ts, kind)
);

CREATE TABLE runs (
    run_id               TEXT PRIMARY KEY,
    kind                 TEXT NOT NULL,   -- 'ingest' | 'score'
    created_utc          TEXT NOT NULL,
    data_start           TEXT,
    data_end             TEXT,
    detector             TEXT,
    settings_fingerprint TEXT NOT NULL,
    code_version         TEXT NOT NULL,
    rows                 INTEGER NOT NULL DEFAULT 0,
    notes                TEXT
);

CREATE TABLE alarms (
    zone          TEXT NOT NULL,
    ts            TEXT NOT NULL,
    detector      TEXT NOT NULL,
    score         REAL,
    run_id        TEXT NOT NULL REFERENCES runs (run_id),
    PRIMARY KEY (zone, ts, detector)
);

CREATE TABLE incidents (
    incident_id     TEXT PRIMARY KEY,     -- stable: zone + start hour + detector
    zone            TEXT NOT NULL,
    detector        TEXT NOT NULL,
    start_ts        TEXT NOT NULL,
    end_ts          TEXT NOT NULL,
    hours           INTEGER NOT NULL,
    extra_flow      REAL NOT NULL,
    est_volume      REAL NOT NULL,
    peak_flow_rise  REAL NOT NULL,
    pressure_change REAL NOT NULL,
    reason          TEXT NOT NULL,
    status          TEXT NOT NULL,        -- IncidentStatus
    outcome         TEXT,                 -- Outcome, once closed
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE incident_events (
    id            INTEGER PRIMARY KEY,
    incident_id   TEXT NOT NULL REFERENCES incidents (incident_id),
    at            TEXT NOT NULL,
    actor         TEXT NOT NULL,
    from_status   TEXT,
    to_status     TEXT NOT NULL,
    note          TEXT
);

CREATE INDEX idx_readings_ts ON readings (ts);
CREATE INDEX idx_incidents_status ON incidents (status);
