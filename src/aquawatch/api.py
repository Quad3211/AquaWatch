"""Read-only REST API over the AquaWatch store (build guide D2).

Run it with ``aquawatch serve`` (local only by default) and open ``/docs`` for
the generated OpenAPI page. Needs the optional extra: ``pip install -e ".[api]"``.

What it does:

* serves what the scoring job already stored: zones, readings, incidents,
  data-quality issues and runs;
* lets a crew lead move an incident through the workflow
  (``NEW -> ACKNOWLEDGED -> FIELD_CHECK -> CLOSED(outcome)``) via
  ``aquawatch.workflow``, so every change is checked and audited.

What it never does: run detection (that is the scoring job's work), or write to,
control or connect to any operational system. Its only writes are incident
status changes in AquaWatch's own SQLite store.

**No logins** (this is a student submission). Locally, ``aquawatch serve`` binds
to 127.0.0.1 and docker-compose publishes it on 127.0.0.1 only. When it is hosted
(docs/DEPLOY.md), set ``AQUAWATCH_API_KEY``: every endpoint except ``/`` and
``/health`` then needs the header ``X-API-Key`` with that value. This is one shared
key between the dashboard and the API, not per-person logins; a real pilot needs
proper authentication (build guide E4).
"""

from __future__ import annotations

import hmac
import math
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from aquawatch.domain import IncidentStatus, Outcome
from aquawatch.errors import DataError
from aquawatch.repository import (
    Database,
    DataQualityRepo,
    IncidentRepo,
    ReadingsRepo,
    RunRepo,
)
from aquawatch.settings import get_settings

NOTICE = (
    "AquaWatch is a research prototype on simulated data. An incident means "
    "'investigate this pattern', not 'a leak is confirmed'."
)


# Set by `aquawatch serve --db`; None means [database] path in the settings.
DB_PATH: Path | None = None


def get_db() -> Iterator[Database]:
    """One store connection per request (path from [database] path / AQUAWATCH__DATABASE__PATH)."""
    db = Database(DB_PATH)
    try:
        yield db
    finally:
        db.close()


Db = Annotated[Database, Depends(get_db)]

KEY_ENV_VAR = "AQUAWATCH_API_KEY"
KEY_HEADER = "X-API-Key"
# Open without a key, so a host's health check and a first visit still work.
OPEN_PATHS = frozenset({"/", "/health"})


def require_key(request: Request) -> None:
    """Check the shared API key when ``AQUAWATCH_API_KEY`` is set (hosted mode).

    Not set (local use): no check. Set: every path outside ``OPEN_PATHS`` needs the
    ``X-API-Key`` header with that value, compared in constant time.
    """
    expected = os.environ.get(KEY_ENV_VAR, "")
    if not expected or request.url.path in OPEN_PATHS:
        return
    given = request.headers.get(KEY_HEADER, "")
    if not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=401,
            detail=f"Missing or wrong API key (send it in the {KEY_HEADER} header).",
        )


app = FastAPI(
    title="AquaWatch API",
    version="0.1.0",
    description=NOTICE + " Read-only analytics: never connects to or controls operational systems.",
    dependencies=[Depends(require_key)],
)


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """DataFrame rows as JSON-safe dicts (NaN becomes null)."""
    rows = frame.astype(object).where(frame.notna(), None).to_dict("records")
    for row in rows:
        for key, value in row.items():
            if isinstance(value, float) and not math.isfinite(value):
                row[key] = None
            elif isinstance(value, pd.Timestamp):
                row[key] = value.isoformat()
    return rows


class TransitionRequest(BaseModel):
    status: IncidentStatus = Field(description="The status to move to (one step at a time).")
    outcome: Outcome | None = Field(default=None, description="Required when closing; otherwise empty.")
    actor: str = Field(default="crew", max_length=80, description="Who made the change (free text).")
    note: str = Field(default="", max_length=1000)


@app.get("/")
def root() -> dict[str, str]:
    return {"name": "AquaWatch API", "notice": NOTICE, "docs": "/docs", "health": "/health"}


@app.get("/health")
def health(db: Db) -> dict[str, Any]:
    """Store status and data freshness: which zones are behind the newest zone."""
    stale_after = get_settings().api.stale_after_hours
    summary = ReadingsRepo(db).summary()
    body: dict[str, Any] = {
        "notice": NOTICE,
        "schema_version": db.schema_version(),
        "checked_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "stale_after_hours": stale_after,
    }
    if summary.empty:
        return body | {"status": "empty", "zones": [], "stale_zones": [], "latest_reading": None}
    last = pd.to_datetime(summary["last"])
    newest = last.max()
    summary["hours_behind"] = ((newest - last) / pd.Timedelta(hours=1)).astype(int)
    stale = sorted(summary.loc[summary["hours_behind"] > stale_after, "zone"].astype(str))
    return body | {
        "status": "degraded" if stale else "ok",
        "latest_reading": newest.isoformat(),
        "zones": _records(summary),
        "stale_zones": stale,
        "open_incidents": int((IncidentRepo(db).all()["status"] != IncidentStatus.CLOSED.value).sum()),
    }


@app.get("/zones")
def zones(db: Db) -> list[dict[str, Any]]:
    """Every zone with its number of readings and first/last timestamp."""
    return _records(ReadingsRepo(db).summary())


@app.get("/zones/{zone}/readings")
def zone_readings(
    zone: str,
    db: Db,
    start: Annotated[datetime | None, Query(description="From (inclusive), e.g. 2026-07-01T00:00")] = None,
    end: Annotated[datetime | None, Query(description="To (exclusive)")] = None,
) -> dict[str, Any]:
    """Hourly flow and pressure for one zone."""
    readings = ReadingsRepo(db)
    if zone not in set(readings.summary()["zone"].astype(str)):
        raise HTTPException(status_code=404, detail=f"Unknown zone: {zone}")
    if start is not None and end is not None and end <= start:
        raise HTTPException(status_code=422, detail="end must be after start")
    frame = readings.load(
        start=None if start is None else pd.Timestamp(start).isoformat(),
        end=None if end is None else pd.Timestamp(end).isoformat(),
    )
    frame = frame[frame["zone"].astype(str) == zone].drop(columns=["hour"], errors="ignore")
    limit = get_settings().api.max_readings
    truncated = len(frame) > limit
    return {
        "zone": zone,
        "rows": min(len(frame), limit),
        "truncated": truncated,
        "readings": _records(frame.head(limit)),
    }


@app.get("/incidents")
def incidents(db: Db, status: IncidentStatus | None = None) -> list[dict[str, Any]]:
    """Incidents, largest estimated extra water first. Each one means 'investigate', not 'leak confirmed'."""
    return _records(IncidentRepo(db).all(status=None if status is None else status.value))


def _incident_body(db: Database, incident_id: str) -> dict[str, Any]:
    repo = IncidentRepo(db)
    try:
        incident = repo.get(incident_id)
    except DataError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "incident_id": incident_id,
        "zone": incident.zone,
        "start": incident.start.isoformat(),
        "end": incident.end.isoformat(),
        "hours": incident.hours,
        "detector": incident.detector,
        "est_volume": incident.est_volume,
        "peak_flow_rise": incident.peak_flow_rise,
        "pressure_change": incident.pressure_change,
        "reason": incident.reason,
        "status": incident.status.value,
        "outcome": incident.outcome.value if incident.outcome else None,
        "meaning": "Investigate this pattern; it is not a confirmed leak.",
        "events": _records(repo.events(incident_id)),
    }


@app.get("/incidents/{incident_id}")
def incident(incident_id: str, db: Db) -> dict[str, Any]:
    """One incident with its full audit trail."""
    return _incident_body(db, incident_id)


@app.patch("/incidents/{incident_id}")
def update_incident(incident_id: str, change: TransitionRequest, db: Db) -> dict[str, Any]:
    """Move an incident one step through the workflow. Illegal moves return 409 and change nothing."""
    from aquawatch.workflow import transition

    _incident_body(db, incident_id)  # 404 if unknown
    try:
        transition(
            db,
            incident_id,
            change.status,
            actor=change.actor or "crew",
            note=change.note,
            outcome=change.outcome,
        )
    except DataError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _incident_body(db, incident_id)


@app.get("/data-quality")
def data_quality(db: Db) -> list[dict[str, Any]]:
    """Meter and data problems found at ingestion (gaps, flat-lines, ...), never reported as leaks."""
    return _records(DataQualityRepo(db).all())


@app.get("/runs/latest")
def latest_run(db: Db) -> dict[str, Any]:
    """The most recent ingest or scoring run: data range, settings fingerprint, code version."""
    runs = RunRepo(db).all()
    if runs.empty:
        raise HTTPException(
            status_code=404, detail="No runs yet. Run `aquawatch replay` and `aquawatch score`."
        )
    return _records(runs.tail(1))[0]


__all__ = ["NOTICE", "app", "get_db"]
