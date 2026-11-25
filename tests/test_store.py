"""Phase C: operational store, ingestion, replay and the scoring job."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from aquawatch import config
from aquawatch.cli import main
from aquawatch.errors import DataError
from aquawatch.ingest import find_dq_issues, ingest_file, replay
from aquawatch.repository import Database, DataQualityRepo, IncidentRepo, ReadingsRepo
from aquawatch.scoring import score_new_hours


@pytest.fixture()
def db(tmp_path: Path):
    database = Database(tmp_path / "store.db")
    yield database
    database.close()


def test_migrations_apply_once(tmp_path: Path):
    path = tmp_path / "store.db"
    with Database(path) as first:
        assert first.schema_version() == 1
    with Database(path) as again:
        assert again.migrate() == []  # nothing left to apply
        assert again.schema_version() == 1


def test_ingesting_the_same_file_twice_changes_nothing(db):
    first = ingest_file(db, config.DEMO_CSV)
    second = ingest_file(db, config.DEMO_CSV)
    assert first.new_rows == 1680 and second.new_rows == 0
    assert db.conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0] == 1680


def test_leak_labels_never_reach_the_store(db):
    ingest_file(db, config.SIM_CSV)
    columns = {row[1] for row in db.conn.execute("PRAGMA table_info(readings)")}
    assert not any("label" in c or "event" in c for c in columns)
    loaded = ReadingsRepo(db).load()
    assert "simulated_leak_label" not in loaded.columns


def test_gaps_and_flatlines_are_recorded_once(db, tmp_path: Path):
    frame = pd.read_csv(config.DEMO_CSV)
    zone1 = frame.index[frame["zone"] == "Zone 01"]
    frame = frame.drop(zone1[10:13])  # a 3-hour gap
    frame.loc[zone1[40:48], "flow_index"] = 33.0  # 8 hours stuck
    path = tmp_path / "gappy.csv"
    frame.to_csv(path, index=False)
    ingest_file(db, path)
    ingest_file(db, path)
    issues = DataQualityRepo(db).all()
    assert sorted(issues["kind"]) == ["flatline", "gap"]
    assert "3 hourly reading(s) missing" in issues.loc[issues["kind"] == "gap", "detail"].iloc[0]


def test_known_supply_cuts_are_not_flatline_issues():
    frame = pd.read_csv(config.SIM_INTERMITTENT_CSV, parse_dates=["timestamp"])
    assert (frame["supply_on"] == 0).sum() > 100
    assert find_dq_issues(frame).empty


def _no_overlapping_incidents(db: Database) -> bool:
    incidents = IncidentRepo(db).all()
    for _, group in incidents.groupby("zone"):
        group = group.sort_values("start_ts")
        if (group["start_ts"].iloc[1:].to_numpy() <= group["end_ts"].iloc[:-1].to_numpy()).any():
            return False
    return True


def test_scoring_job_is_incremental_and_idempotent(db):
    replay(db, "simulated", until="2026-07-31 00:00")
    first = score_new_hours(db)
    assert first.hours_scored > 0 and first.incidents_created > 0
    assert score_new_hours(db).nothing_new  # nothing new: no-op
    alarms_before = db.conn.execute("SELECT COUNT(*) FROM alarms").fetchone()[0]

    for _ in range(4):  # data keeps arriving, the job keeps running
        replay(db, "simulated", hours=12)
        step = score_new_hours(db)
        assert step.hours_scored == 12 * 5  # only the new hours, all 5 zones
    assert db.conn.execute("SELECT COUNT(*) FROM alarms").fetchone()[0] >= alarms_before
    assert _no_overlapping_incidents(db)  # extended, never duplicated
    statuses = set(IncidentRepo(db).all()["status"])
    assert statuses == {"new"}  # the job never changes a crew's status


def test_scoring_needs_enough_history(db):
    with pytest.raises(DataError, match="no readings"):
        score_new_hours(db)
    replay(db, "simulated", until="2026-06-10 00:00")
    assert score_new_hours(db).nothing_new  # warm-up not over yet: nothing to score
    with pytest.raises(DataError, match="Unknown detector"):
        score_new_hours(db, "Crystal ball")


def test_cli_store_commands(tmp_path: Path, capsys):
    store = str(tmp_path / "cli.db")
    assert main(["db", "--db", store]) == 0
    assert main(["replay", "--dataset", "intermittent", "--until", "2026-07-31 00:00", "--db", store]) == 0
    assert main(["score", "--db", store]) == 0
    assert main(["score", "--db", store]) == 0
    assert main(["status", "--db", store]) == 0
    out = capsys.readouterr().out
    assert "schema version 1" in out
    assert "nothing new to score" in out
    assert "Readings per zone" in out and "Incidents:" in out
