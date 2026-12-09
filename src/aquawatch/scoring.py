"""The scheduled scoring job (build guide C3).

Owner: Nickel Small

``score_new_hours`` is what an hourly scheduler (cron, Windows Task Scheduler)
runs via ``aquawatch score``:

1. Find the hours not yet scored by the chosen detector (``[scoring]
   detector``; by default the vote, the most consistent in testing).
2. Fit the detector on up to ``training_days`` of history before those hours
   (no labels; supply cuts and suspect readings handled as everywhere else).
3. Store the alarm hours in ``alarms``.
4. Rebuild incidents over the last ``incident_lookback_days`` from the stored
   and new alarms, and upsert them: new incidents open as "new"; ongoing ones
   are extended; their status is never touched (that is the crew workflow);
   CLOSED incidents are left alone so field outcomes stay frozen.
5. Record the run (window, settings fingerprint, code version).

It is idempotent: with no new readings it does nothing, and re-running a window
cannot duplicate alarms or incidents. An incident that has been running for
started before the training window is re-opened under a new id, a known limit
of this simple design (training_days is far longer than any realistic incident).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from aquawatch.alerts import build_incidents
from aquawatch.detectors import REGISTRY
from aquawatch.domain import RunInfo
from aquawatch.errors import DataError
from aquawatch.pipeline import prepare, restore_readings
from aquawatch.repository import AlarmRepo, Database, IncidentRepo, ReadingsRepo, RunRepo
from aquawatch.settings import get_settings

HOUR = pd.Timedelta(hours=1)


@dataclass(frozen=True)
class ScoreResult:
    detector: str
    window_start: pd.Timestamp | None
    window_end: pd.Timestamp | None
    hours_scored: int
    alarm_hours: int
    incidents_created: int
    incidents_updated: int
    run_id: str | None

    @property
    def nothing_new(self) -> bool:
        return self.hours_scored == 0


def _detector_class(name: str) -> type:
    for cls in REGISTRY:
        if cls.name == name:
            return cls
    raise DataError(f"Unknown detector {name!r}; choose from {[c.name for c in REGISTRY]}")


def score_new_hours(db: Database, detector_name: str | None = None) -> ScoreResult:
    settings = get_settings()
    cfg = settings.scoring
    name = detector_name or cfg.detector
    detector = _detector_class(name)()
    readings, runs = ReadingsRepo(db), RunRepo(db)

    latest = readings.latest_ts()
    if latest is None:
        raise DataError("The store has no readings yet. Run `aquawatch ingest` or `aquawatch replay` first.")
    first = pd.Timestamp(db.conn.execute("SELECT MIN(ts) FROM readings").fetchone()[0])
    last_scored = runs.last_scored_ts(name)
    window_start = (
        last_scored + HOUR if last_scored is not None else first + pd.Timedelta(days=cfg.min_training_days)
    )
    if window_start > latest:
        return ScoreResult(name, None, None, 0, 0, 0, 0, None)

    train = readings.load(start=window_start - pd.Timedelta(days=cfg.training_days), end=window_start)
    span_days = (
        (train["timestamp"].max() - train["timestamp"].min()) / pd.Timedelta(days=1) if len(train) else 0
    )
    if span_days < cfg.min_training_days - 1:
        raise DataError(
            f"Only {span_days:.0f} days of history before {window_start}; "
            f"scoring needs at least {cfg.min_training_days}."
        )
    new = readings.load(start=window_start, end=latest + HOUR)

    prepared = prepare(train, new)
    detector.fit(prepared.healthy_train)
    scores = detector.score(prepared.later)
    alarms = detector.alarms(prepared.later).where(~prepared.no_alarm, 0).astype(int)
    scored_new = restore_readings(prepared.later).assign(flag=alarms, score=scores)

    run = RunInfo.create("score", window_start, latest, settings.fingerprint())
    runs.record(run, "score", detector=name, rows=len(scored_new))
    flagged = scored_new[scored_new["flag"] == 1]
    AlarmRepo(db).upsert(flagged[["zone", "timestamp", "score"]], name, run.run_id)

    merge_gap = pd.Timedelta(hours=settings.app.incident_merge_hours)
    lookback_start = window_start - pd.Timedelta(days=cfg.incident_lookback_days)
    # Start the rebuild where any stored incident overlapping the lookback began,
    # so a rebuilt incident keeps its original start (and therefore its id).
    open_from = db.conn.execute(
        "SELECT MIN(start_ts) FROM incidents WHERE detector = ? AND end_ts >= ?",
        (name, lookback_start.strftime("%Y-%m-%d %H:%M:%S")),
    ).fetchone()[0]
    if open_from is not None:
        lookback_start = min(lookback_start, pd.Timestamp(open_from))
    history = restore_readings(prepared.train)
    history = history[history["timestamp"] >= lookback_start]
    stored = AlarmRepo(db).load(name, start=str(lookback_start))
    stored_keys = set(zip(stored["zone"], stored["timestamp"], strict=True))
    history = history.assign(
        flag=[int((z, t) in stored_keys) for z, t in zip(history["zone"], history["timestamp"], strict=True)]
    )
    frame = pd.concat([history, scored_new], ignore_index=True)
    incidents = build_incidents(
        frame, prediction_col="flag", detector=name, max_gap_hours=settings.app.incident_merge_hours
    )
    # Only incidents that reach the newly scored hours can have changed.
    touching = [inc for inc in incidents if inc.end >= window_start - merge_gap]
    created, updated = IncidentRepo(db).upsert(touching)
    return ScoreResult(
        name, window_start, latest, len(scored_new), int(alarms.sum()), created, updated, run.run_id
    )
