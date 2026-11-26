"""The operational store: SQLite database, migrations and repositories (build guide C1).

Owner: Nicholas Smalling

All SQL lives in this module; the rest of AquaWatch works with DataFrames and
``aquawatch.domain`` types. SQLite ships with Python, so there is no server and
no new dependency (ADR 0003); the repository layer keeps a later move to
DuckDB or PostgreSQL contained to this file.

Schema changes are numbered SQL files in ``aquawatch/migrations``. ``migrate``
applies the ones not yet applied, in order, and records them in
``schema_version``.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from aquawatch.config import PROJECT_ROOT
from aquawatch.domain import Incident, IncidentStatus, Outcome, RunInfo
from aquawatch.errors import DataError
from aquawatch.settings import get_settings

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
TS_FORMAT = "%Y-%m-%d %H:%M:%S"


def now_utc() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def ts_text(value: pd.Timestamp | str) -> str:
    return pd.Timestamp(value).strftime(TS_FORMAT)


def default_db_path() -> Path:
    path = Path(get_settings().database.path)
    return path if path.is_absolute() else PROJECT_ROOT / path


class Database:
    """A connection to the AquaWatch store, migrated on open."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.conn = sqlite3.connect(self.path)
        except sqlite3.OperationalError as exc:  # locked, read-only or invalid location
            raise DataError(f"Cannot open the AquaWatch store at {self.path}: {exc}") from exc
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.migrate()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Commit on success, roll back on any error (writes are all-or-nothing)."""
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def migrate(self) -> list[str]:
        """Apply pending migrations in order; returns the names applied."""
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version "
            "(version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT)"
        )
        done = {row[0] for row in self.conn.execute("SELECT version FROM schema_version")}
        applied = []
        for script in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = int(script.name.split("_", 1)[0])
            if version in done:
                continue
            with self.transaction() as conn:
                conn.executescript(script.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_version VALUES (?, ?, ?)", (version, script.name, now_utc()))
            applied.append(script.name)
        return applied

    def schema_version(self) -> int:
        row = self.conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
        return int(row[0] or 0)


class ReadingsRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert(self, frame: pd.DataFrame, source: str) -> int:
        """Insert or replace readings keyed by (zone, ts). Loading the same data twice changes nothing."""
        supply = frame["supply_on"] if "supply_on" in frame.columns else pd.Series(None, index=frame.index)
        stamp = now_utc()
        rows = [
            (
                zone,
                ts_text(ts),
                float(flow),
                float(pressure),
                None if pd.isna(on) else int(on),
                source,
                stamp,
            )
            for zone, ts, flow, pressure, on in zip(
                frame["zone"],
                frame["timestamp"],
                frame["flow_index"],
                frame["pressure_index"],
                supply,
                strict=True,
            )
        ]
        with self.db.transaction() as conn:
            conn.executemany(
                """INSERT INTO readings (zone, ts, flow, pressure, supply_on, source, ingested_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (zone, ts) DO UPDATE SET
                     flow = excluded.flow, pressure = excluded.pressure,
                     supply_on = excluded.supply_on, source = excluded.source""",
                rows,
            )
        return len(rows)

    def load(self, start: str | None = None, end: str | None = None) -> pd.DataFrame:
        """Readings in [start, end) as the pipeline's frame (zone, timestamp, flow_index, ...)."""
        query = "SELECT zone, ts, flow, pressure, supply_on FROM readings WHERE 1=1"
        params: list[str] = []
        if start is not None:
            query += " AND ts >= ?"
            params.append(ts_text(start))
        if end is not None:
            query += " AND ts < ?"
            params.append(ts_text(end))
        frame = pd.read_sql_query(query + " ORDER BY zone, ts", self.db.conn, params=params)
        frame = frame.rename(columns={"ts": "timestamp", "flow": "flow_index", "pressure": "pressure_index"})
        frame["timestamp"] = pd.to_datetime(frame["timestamp"])
        frame["hour"] = frame["timestamp"].dt.hour
        if frame["supply_on"].isna().all():
            frame = frame.drop(columns="supply_on")
        else:
            frame["supply_on"] = frame["supply_on"].fillna(1).astype(int)
        return frame

    def summary(self) -> pd.DataFrame:
        return pd.read_sql_query(
            "SELECT zone, COUNT(*) AS readings, MIN(ts) AS first, MAX(ts) AS last "
            "FROM readings GROUP BY zone",
            self.db.conn,
        )

    def latest_ts(self) -> pd.Timestamp | None:
        row = self.db.conn.execute("SELECT MAX(ts) FROM readings").fetchone()
        return pd.Timestamp(row[0]) if row[0] else None


class DataQualityRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def record(self, issues: pd.DataFrame, source: str) -> int:
        """Store issues (zone, start, end, kind, detail); repeats of the same issue are ignored."""
        rows = [
            (r.zone, ts_text(r.start), ts_text(r.end), r.kind, r.detail, source, now_utc())
            for r in issues.itertuples()
        ]
        with self.db.transaction() as conn:
            before = conn.total_changes
            conn.executemany(
                """INSERT INTO dq_issues (zone, start_ts, end_ts, kind, detail, source, found_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (zone, start_ts, kind) DO NOTHING""",
                rows,
            )
            return conn.total_changes - before

    def all(self) -> pd.DataFrame:
        return pd.read_sql_query("SELECT * FROM dq_issues ORDER BY zone, start_ts", self.db.conn)


class RunRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def record(
        self, run: RunInfo, kind: str, *, detector: str | None = None, rows: int = 0, notes: str = ""
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO runs (run_id, kind, created_utc, data_start, data_end, detector,
                                     settings_fingerprint, code_version, rows, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    run.run_id,
                    kind,
                    run.created_utc,
                    run.data_start,
                    run.data_end,
                    detector,
                    run.settings_fingerprint,
                    run.code_version,
                    rows,
                    notes,
                ),
            )

    def last_scored_ts(self, detector: str) -> pd.Timestamp | None:
        row = self.db.conn.execute(
            "SELECT MAX(data_end) FROM runs WHERE kind = 'score' AND detector = ?", (detector,)
        ).fetchone()
        return pd.Timestamp(row[0]) if row[0] else None

    def all(self) -> pd.DataFrame:
        return pd.read_sql_query("SELECT * FROM runs ORDER BY created_utc", self.db.conn)


class AlarmRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert(self, alarms: pd.DataFrame, detector: str, run_id: str) -> int:
        """Store alarm hours (zone, timestamp, score) for one detector."""
        rows = [
            (zone, ts_text(ts), detector, None if pd.isna(score) else float(score), run_id)
            for zone, ts, score in zip(alarms["zone"], alarms["timestamp"], alarms["score"], strict=True)
        ]
        with self.db.transaction() as conn:
            conn.executemany(
                """INSERT INTO alarms (zone, ts, detector, score, run_id) VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (zone, ts, detector) DO NOTHING""",
                rows,
            )
        return len(rows)

    def load(self, detector: str, start: str | None = None) -> pd.DataFrame:
        query, params = "SELECT zone, ts, score FROM alarms WHERE detector = ?", [detector]
        if start is not None:
            query += " AND ts >= ?"
            params.append(ts_text(start))
        frame = pd.read_sql_query(query, self.db.conn, params=params)
        frame["timestamp"] = pd.to_datetime(frame.pop("ts"))
        return frame


class IncidentRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert(self, incidents: list[Incident]) -> tuple[int, int]:
        """Create new incidents and extend open ones (same id = same zone, start and detector).

        Status and outcome of existing incidents are never overwritten here: those
        belong to the workflow (step D1). CLOSED incidents are frozen (metrics stay
        put) so ``field_outcomes`` remains a stable label. Returns (created, updated).
        """
        created = updated = 0
        stamp = now_utc()
        with self.db.transaction() as conn:
            for inc in incidents:
                exists = conn.execute(
                    "SELECT 1 FROM incidents WHERE incident_id = ?", (inc.incident_id,)
                ).fetchone()
                values = (
                    ts_text(inc.end),
                    inc.hours,
                    inc.extra_flow,
                    inc.est_volume,
                    inc.peak_flow_rise,
                    inc.pressure_change,
                    inc.reason,
                    stamp,
                )
                if exists:
                    # Skip CLOSED rows so field labels do not drift after close.
                    changed = conn.execute(
                        """UPDATE incidents SET end_ts = ?, hours = ?, extra_flow = ?, est_volume = ?,
                           peak_flow_rise = ?, pressure_change = ?, reason = ?, updated_at = ?
                           WHERE incident_id = ? AND status != ?""",
                        (*values, inc.incident_id, IncidentStatus.CLOSED.value),
                    ).rowcount
                    if changed:
                        updated += 1
                else:
                    conn.execute(
                        """INSERT INTO incidents (incident_id, zone, detector, start_ts, end_ts, hours,
                           extra_flow, est_volume, peak_flow_rise, pressure_change, reason, status,
                           outcome, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)""",
                        (
                            inc.incident_id,
                            inc.zone,
                            inc.detector,
                            ts_text(inc.start),
                            *values[:-1],
                            IncidentStatus.NEW.value,
                            stamp,
                            stamp,
                        ),
                    )
                    conn.execute(
                        """INSERT INTO incident_events (incident_id, at, actor, from_status, to_status, note)
                           VALUES (?, ?, 'aquawatch', NULL, ?, 'opened by scoring job')""",
                        (inc.incident_id, stamp, IncidentStatus.NEW.value),
                    )
                    created += 1
        return created, updated

    def all(self, status: str | None = None) -> pd.DataFrame:
        query, params = "SELECT * FROM incidents", []
        if status is not None:
            query += " WHERE status = ?"
            params.append(status)
        return pd.read_sql_query(query + " ORDER BY est_volume DESC", self.db.conn, params=params)

    def get(self, incident_id: str) -> Incident:
        """Load one incident; raises DataError if it does not exist."""
        cursor = self.db.conn.execute("SELECT * FROM incidents WHERE incident_id = ?", (incident_id,))
        row = cursor.fetchone()
        if row is None:
            raise DataError(f"Unknown incident: {incident_id}")
        data = dict(zip([col[0] for col in cursor.description], row, strict=True))
        outcome_raw = data["outcome"]
        return Incident(
            zone=str(data["zone"]),
            start=pd.Timestamp(data["start_ts"]),
            end=pd.Timestamp(data["end_ts"]),
            hours=int(data["hours"]),
            detector=str(data["detector"]),
            extra_flow=float(data["extra_flow"]),
            est_volume=float(data["est_volume"]),
            peak_flow_rise=float(data["peak_flow_rise"]),
            pressure_change=float(data["pressure_change"]),
            reason=str(data["reason"]),
            status=IncidentStatus(data["status"]),
            outcome=Outcome(outcome_raw) if outcome_raw else None,
        )

    def apply_transition(
        self,
        incident_id: str,
        *,
        from_status: IncidentStatus,
        to_status: IncidentStatus,
        actor: str,
        note: str = "",
        outcome: Outcome | None = None,
    ) -> Incident:
        """Persist a status change and its audit event in one transaction.

        Closing requires an outcome. Non-close moves leave ``outcome`` untouched
        (defense in depth; callers should go through ``workflow.transition``).
        """
        if to_status is IncidentStatus.CLOSED and outcome is None:
            raise DataError("Closing an incident requires an outcome")
        if to_status is not IncidentStatus.CLOSED and outcome is not None:
            raise DataError("Outcome is only set when closing an incident")

        stamp = now_utc()
        with self.db.transaction() as conn:
            if to_status is IncidentStatus.CLOSED:
                updated = conn.execute(
                    """UPDATE incidents SET status = ?, outcome = ?, updated_at = ?
                       WHERE incident_id = ? AND status = ?""",
                    (
                        to_status.value,
                        outcome.value if outcome is not None else None,
                        stamp,
                        incident_id,
                        from_status.value,
                    ),
                ).rowcount
            else:
                updated = conn.execute(
                    """UPDATE incidents SET status = ?, updated_at = ?
                       WHERE incident_id = ? AND status = ?""",
                    (to_status.value, stamp, incident_id, from_status.value),
                ).rowcount
            if updated != 1:
                raise DataError(
                    f"Incident {incident_id} changed underfoot (expected status {from_status.value})"
                )
            event_note = note or None
            if to_status is IncidentStatus.CLOSED and outcome is not None:
                outcome_bit = f"outcome={outcome.value}"
                event_note = f"{event_note}; {outcome_bit}" if event_note else outcome_bit
            conn.execute(
                """INSERT INTO incident_events
                   (incident_id, at, actor, from_status, to_status, note)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    incident_id,
                    stamp,
                    actor,
                    from_status.value,
                    to_status.value,
                    event_note,
                ),
            )
        return self.get(incident_id)

    def events(self, incident_id: str) -> pd.DataFrame:
        return pd.read_sql_query(
            "SELECT * FROM incident_events WHERE incident_id = ? ORDER BY id",
            self.db.conn,
            params=[incident_id],
        )


__all__ = [
    "AlarmRepo",
    "Database",
    "DataQualityRepo",
    "IncidentRepo",
    "Outcome",
    "ReadingsRepo",
    "RunRepo",
]
