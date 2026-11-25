"""Ingestion into the operational store, and a replay "fake live feed" (build guide C2).

Owner: Nicholas Smalling

``ingest_file`` validates a CSV export with the same schema as everything
else, upserts it (loading the same file twice changes nothing), and records
data-quality issues (gaps and flat-lines) in ``dq_issues``. Leak labels, if
the file has any (simulated data), are dropped: the store holds only what a
utility would actually send.

``replay`` feeds one of the simulated datasets into the store up to a point
in time, so the scoring job can be demonstrated and tested as if data were
arriving live.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from aquawatch import config
from aquawatch.data_loader import LABEL_COLUMNS, load_sensor_csv
from aquawatch.domain import RunInfo
from aquawatch.errors import DataError
from aquawatch.repository import Database, DataQualityRepo, ReadingsRepo, RunRepo
from aquawatch.sensor_health import flatline_mask
from aquawatch.settings import get_settings

REPLAY_SOURCES = {"simulated": config.SIM_CSV, "intermittent": config.SIM_INTERMITTENT_CSV}


@dataclass(frozen=True)
class IngestResult:
    source: str
    rows: int
    new_rows: int
    new_issues: int


def find_dq_issues(frame: pd.DataFrame) -> pd.DataFrame:
    """Gaps (missing hours) and flat-lines per zone as (zone, start, end, kind, detail).

    Hours with a known supply cut (``supply_on`` = 0) are not flat-line issues.
    """
    rows = []
    for zone, group in frame.sort_values("timestamp").groupby("zone"):
        ts = group["timestamp"]
        gaps = ts.diff() > pd.Timedelta(hours=1)
        for later, earlier in zip(ts[gaps], ts.shift()[gaps], strict=True):
            missing = int((later - earlier) / pd.Timedelta(hours=1)) - 1
            rows.append(
                {
                    "zone": zone,
                    "start": earlier + pd.Timedelta(hours=1),
                    "end": later - pd.Timedelta(hours=1),
                    "kind": "gap",
                    "detail": f"{missing} hourly reading(s) missing",
                }
            )
    flat = flatline_mask(frame)
    if "supply_on" in frame.columns:
        flat &= frame["supply_on"].ne(0)
    flagged = frame[flat].sort_values(["zone", "timestamp"])
    if not flagged.empty:
        run = (flagged["timestamp"].diff() != pd.Timedelta(hours=1)) | flagged["zone"].ne(
            flagged["zone"].shift()
        )
        for _, part in flagged.groupby(run.cumsum()):
            rows.append(
                {
                    "zone": part["zone"].iloc[0],
                    "start": part["timestamp"].min(),
                    "end": part["timestamp"].max(),
                    "kind": "flatline",
                    "detail": f"flow stuck at {part['flow_index'].iloc[0]:g} for {len(part)} h",
                }
            )
    return pd.DataFrame(rows, columns=["zone", "start", "end", "kind", "detail"])


def ingest_frame(db: Database, frame: pd.DataFrame, source: str) -> IngestResult:
    """Upsert validated readings and record data-quality issues and an ingest run."""
    readings = ReadingsRepo(db)
    before = db.conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
    clean = frame.drop(columns=[c for c in LABEL_COLUMNS if c in frame.columns])
    rows = readings.upsert(clean, source)
    new_rows = db.conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0] - before
    issues = DataQualityRepo(db).record(find_dq_issues(clean), source)
    run = RunInfo.create(
        "ingest", clean["timestamp"].min(), clean["timestamp"].max(), get_settings().fingerprint()
    )
    RunRepo(db).record(run, "ingest", rows=rows, notes=f"{source}: {new_rows} new, {issues} new issues")
    return IngestResult(source, rows, new_rows, issues)


def ingest_file(db: Database, path: Path) -> IngestResult:
    """Validate and ingest one CSV export (same columns as the project's CSVs)."""
    return ingest_frame(db, load_sensor_csv(path), source=Path(path).name)


def replay(db: Database, dataset: str, *, until: str | None = None, hours: int | None = None) -> IngestResult:
    """Feed a simulated dataset into the store, as if it were arriving live.

    ``until``: ingest everything up to and including this time. ``hours``: add
    this many more hours after what the store already holds. One of them is
    required; repeating a replay is harmless (upsert).
    """
    if dataset not in REPLAY_SOURCES:
        raise DataError(f"Unknown replay dataset {dataset!r}; choose from {sorted(REPLAY_SOURCES)}")
    frame = load_sensor_csv(REPLAY_SOURCES[dataset])
    if until is not None:
        end = pd.Timestamp(until)
    elif hours is not None:
        latest = ReadingsRepo(db).latest_ts()
        start = latest if latest is not None else frame["timestamp"].min() - pd.Timedelta(hours=1)
        end = start + pd.Timedelta(hours=hours)
    else:
        raise DataError("Give --until or --hours for a replay.")
    part = frame[frame["timestamp"] <= end]
    if part.empty:
        raise DataError(f"No {dataset} readings at or before {end}.")
    return ingest_frame(db, part, source=f"replay:{dataset}")
