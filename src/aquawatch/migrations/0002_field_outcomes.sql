-- Phase D1: closed incidents with outcomes are the field labels we can later
-- evaluate against. Keep this as a view so the source of truth stays `incidents`.

CREATE VIEW field_outcomes AS
SELECT
    incident_id,
    zone,
    detector,
    start_ts,
    end_ts,
    hours,
    est_volume,
    outcome,
    status,
    updated_at
FROM incidents
WHERE status = 'closed' AND outcome IS NOT NULL;
