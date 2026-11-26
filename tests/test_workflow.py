"""Phase D1: incident workflow state machine and audited transitions."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from aquawatch.cli import main
from aquawatch.domain import IncidentStatus, Outcome
from aquawatch.errors import DataError
from aquawatch.ingest import replay
from aquawatch.repository import Database, IncidentRepo
from aquawatch.scoring import score_new_hours
from aquawatch.workflow import TRANSITIONS, acknowledge, close, field_check, transition


@pytest.fixture()
def db(tmp_path: Path):
    database = Database(tmp_path / "store.db")
    yield database
    database.close()


def _seed_incident(db: Database) -> str:
    """Put one NEW incident in the store via the scoring job."""
    replay(db, "simulated", until="2026-07-31 00:00")
    result = score_new_hours(db)
    assert result.incidents_created > 0
    row = IncidentRepo(db).all(status=IncidentStatus.NEW.value).iloc[0]
    return str(row["incident_id"])


def test_allowed_transition_table():
    assert TRANSITIONS[IncidentStatus.NEW] == frozenset({IncidentStatus.ACKNOWLEDGED})
    assert TRANSITIONS[IncidentStatus.ACKNOWLEDGED] == frozenset({IncidentStatus.FIELD_CHECK})
    assert TRANSITIONS[IncidentStatus.FIELD_CHECK] == frozenset({IncidentStatus.CLOSED})
    assert TRANSITIONS[IncidentStatus.CLOSED] == frozenset()


def test_happy_path_writes_audit_events(db):
    incident_id = _seed_incident(db)
    repo = IncidentRepo(db)

    acknowledge(db, incident_id, actor="crew-a", note="seen on dashboard")
    field_check(db, incident_id, actor="crew-a", note="van dispatched")
    close(db, incident_id, outcome=Outcome.NO_LEAK_FOUND, actor="crew-a", note="meter OK")

    row = repo.get(incident_id)
    assert row.status is IncidentStatus.CLOSED
    assert row.outcome is Outcome.NO_LEAK_FOUND

    events = repo.events(incident_id)
    # open + ack + field_check + close
    assert list(events["to_status"]) == [
        IncidentStatus.NEW.value,
        IncidentStatus.ACKNOWLEDGED.value,
        IncidentStatus.FIELD_CHECK.value,
        IncidentStatus.CLOSED.value,
    ]
    assert events.iloc[-1]["actor"] == "crew-a"
    assert "meter OK" in str(events.iloc[-1]["note"])


def test_illegal_transition_raises_and_changes_nothing(db):
    incident_id = _seed_incident(db)
    repo = IncidentRepo(db)
    before = repo.get(incident_id)

    with pytest.raises(DataError, match="cannot move"):
        transition(db, incident_id, IncidentStatus.FIELD_CHECK, actor="crew-a")
    with pytest.raises(DataError, match="cannot move"):
        close(db, incident_id, outcome=Outcome.LEAK_CONFIRMED, actor="crew-a")

    after = repo.get(incident_id)
    assert after.status is before.status
    assert after.outcome is None
    assert len(repo.events(incident_id)) == 1  # only the open event


def test_close_requires_outcome(db):
    incident_id = _seed_incident(db)
    acknowledge(db, incident_id, actor="ops")
    field_check(db, incident_id, actor="ops")
    with pytest.raises(DataError, match="outcome"):
        transition(db, incident_id, IncidentStatus.CLOSED, actor="ops", outcome=None)


def test_scoring_still_never_changes_status(db):
    incident_id = _seed_incident(db)
    acknowledge(db, incident_id, actor="ops", note="claimed")
    replay(db, "simulated", hours=12)
    score_new_hours(db)
    assert IncidentRepo(db).get(incident_id).status is IncidentStatus.ACKNOWLEDGED


def test_upsert_does_not_mutate_closed_incidents(db):
    """Once closed, metrics freeze so field_outcomes stay stable labels."""
    from aquawatch.domain import Incident

    incident_id = _seed_incident(db)
    acknowledge(db, incident_id, actor="ops")
    field_check(db, incident_id, actor="ops")
    close(db, incident_id, outcome=Outcome.LEAK_CONFIRMED, actor="ops")

    repo = IncidentRepo(db)
    before = repo.get(incident_id)
    frozen = Incident(
        zone=before.zone,
        start=before.start,
        end=before.end + pd.Timedelta(hours=6),
        hours=before.hours + 6,
        detector=before.detector,
        extra_flow=before.extra_flow + 10,
        est_volume=before.est_volume + 100,
        peak_flow_rise=before.peak_flow_rise + 1,
        pressure_change=before.pressure_change - 1,
        reason="should not stick",
        status=IncidentStatus.NEW,  # scoring payloads always look like NEW
    )
    assert frozen.incident_id == incident_id
    created, updated = repo.upsert([frozen])
    assert created == 0 and updated == 0

    after = repo.get(incident_id)
    assert after.status is IncidentStatus.CLOSED
    assert after.outcome is Outcome.LEAK_CONFIRMED
    assert after.end == before.end
    assert after.hours == before.hours
    assert after.est_volume == before.est_volume
    assert after.reason == before.reason

    outcomes = pd.read_sql_query(
        "SELECT est_volume, hours, end_ts FROM field_outcomes WHERE incident_id = ?",
        db.conn,
        params=[incident_id],
    )
    assert float(outcomes.iloc[0]["est_volume"]) == before.est_volume
    assert int(outcomes.iloc[0]["hours"]) == before.hours


def test_unknown_incident_raises(db):
    with pytest.raises(DataError, match="Unknown incident"):
        IncidentRepo(db).get("does-not-exist")
    with pytest.raises(DataError, match="Unknown incident"):
        acknowledge(db, "does-not-exist", actor="ops")


def test_outcome_only_allowed_when_closing(db):
    incident_id = _seed_incident(db)
    with pytest.raises(DataError, match="Outcome is only set"):
        transition(
            db,
            incident_id,
            IncidentStatus.ACKNOWLEDGED,
            actor="ops",
            outcome=Outcome.NO_LEAK_FOUND,
        )


def test_field_outcomes_view_lists_closed_only(db):
    incident_id = _seed_incident(db)
    acknowledge(db, incident_id, actor="ops")
    field_check(db, incident_id, actor="ops")
    close(db, incident_id, outcome=Outcome.DATA_ISSUE, actor="ops")

    # Open another NEW incident and leave it open
    open_ids = set(IncidentRepo(db).all(status=IncidentStatus.NEW.value)["incident_id"])
    assert incident_id not in open_ids

    outcomes = pd.read_sql_query("SELECT * FROM field_outcomes", db.conn)
    assert incident_id in set(outcomes["incident_id"])
    assert set(outcomes["status"]) == {IncidentStatus.CLOSED.value}
    assert Outcome.DATA_ISSUE.value in set(outcomes["outcome"])


def test_migrations_reach_version_2(tmp_path: Path):
    path = tmp_path / "store.db"
    with Database(path) as first:
        assert first.schema_version() == 2
        names = {row[0] for row in first.conn.execute("SELECT name FROM schema_version")}
        assert "0002_field_outcomes.sql" in names
    with Database(path) as again:
        assert again.migrate() == []
        assert again.schema_version() == 2


def test_cli_incidents_commands(tmp_path: Path, capsys):
    store = str(tmp_path / "cli.db")
    assert main(["db", "--db", store]) == 0
    assert main(["replay", "--dataset", "simulated", "--until", "2026-07-31 00:00", "--db", store]) == 0
    assert main(["score", "--db", store]) == 0
    assert main(["incidents", "list", "--db", store]) == 0
    listed = capsys.readouterr().out
    assert "incident_id" in listed or "status" in listed.lower() or "new" in listed

    with Database(store) as db:
        incident_id = str(IncidentRepo(db).all().iloc[0]["incident_id"])

    assert main(["incidents", "show", incident_id, "--db", store]) == 0
    assert main(["incidents", "ack", incident_id, "--actor", "tester", "--note", "seen", "--db", store]) == 0
    assert main(["incidents", "check", incident_id, "--actor", "tester", "--db", store]) == 0
    assert (
        main(
            [
                "incidents",
                "close",
                incident_id,
                "--outcome",
                "no_leak_found",
                "--actor",
                "tester",
                "--db",
                store,
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "closed" in out.lower() or "no_leak_found" in out

    # Illegal from CLOSED
    assert main(["incidents", "ack", incident_id, "--db", store]) == 2
