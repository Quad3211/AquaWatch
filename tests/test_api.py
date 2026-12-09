"""Tests for the read-only REST API (src/aquawatch/api.py, build guide D2)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from aquawatch import api  # noqa: E402
from aquawatch.domain import IncidentStatus  # noqa: E402
from aquawatch.ingest import replay  # noqa: E402
from aquawatch.repository import Database  # noqa: E402
from aquawatch.scoring import score_new_hours  # noqa: E402


@pytest.fixture(scope="module")
def store(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A store with simulated readings and the incidents the scoring job opened."""
    path = tmp_path_factory.mktemp("api") / "store.db"
    with Database(path) as db:
        replay(db, "simulated", until="2026-07-31 00:00")
        assert score_new_hours(db).incidents_created > 0
    return path


@pytest.fixture()
def client(store: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(api, "DB_PATH", store)
    monkeypatch.delenv(api.KEY_ENV_VAR, raising=False)  # local mode: no key
    return TestClient(api.app)


@pytest.fixture()
def empty_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(api, "DB_PATH", tmp_path / "empty.db")
    monkeypatch.delenv(api.KEY_ENV_VAR, raising=False)
    return TestClient(api.app)


def _first_incident(client: TestClient, status: str = "new") -> str:
    rows = client.get("/incidents", params={"status": status}).json()
    assert rows, f"no {status} incidents in the test store"
    return str(rows[0]["incident_id"])


def test_root_carries_the_honesty_notice(client: TestClient):
    body = client.get("/").json()
    assert "simulated" in body["notice"] and "not 'a leak is confirmed'" in body["notice"]
    assert client.get("/openapi.json").status_code == 200


def test_health_reports_freshness(client: TestClient):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["stale_zones"] == []
    assert (
        body["schema_version"] >= 1 and body["latest_reading"] == "2026-07-31T00:00:00"
    )  # replay "until" is inclusive
    assert {z["zone"] for z in body["zones"]} == {z["zone"] for z in client.get("/zones").json()}
    assert body["open_incidents"] > 0


def test_health_flags_a_zone_that_stopped_reporting(client: TestClient, store: Path, monkeypatch):
    with Database(store) as db:
        zone = db.conn.execute("SELECT MIN(zone) FROM readings").fetchone()[0]
        db.conn.execute("DELETE FROM readings WHERE zone = ? AND ts >= '2026-07-30 00:00:00'", (zone,))
        db.conn.commit()
        try:
            body = client.get("/health").json()
            assert body["status"] == "degraded" and body["stale_zones"] == [zone]
        finally:
            db.conn.rollback()
    # put the store back for the other tests
    with Database(store) as db:
        replay(db, "simulated", until="2026-07-31 00:00")


def test_empty_store(empty_client: TestClient):
    assert empty_client.get("/health").json()["status"] == "empty"
    assert empty_client.get("/zones").json() == []
    assert empty_client.get("/runs/latest").status_code == 404


def test_zone_readings(client: TestClient):
    zone = client.get("/zones").json()[0]["zone"]
    body = client.get(
        f"/zones/{zone}/readings", params={"start": "2026-07-01T00:00", "end": "2026-07-02T00:00"}
    ).json()
    assert body["rows"] == 24 and not body["truncated"]
    assert {"timestamp", "flow_index", "pressure_index"} <= set(body["readings"][0])
    assert client.get("/zones/Nowhere/readings").status_code == 404
    bad = client.get(f"/zones/{zone}/readings", params={"start": "2026-07-02", "end": "2026-07-01"})
    assert bad.status_code == 422


def test_incidents_and_detail(client: TestClient):
    rows = client.get("/incidents").json()
    volumes = [r["est_volume"] for r in rows]
    assert volumes == sorted(volumes, reverse=True)
    detail = client.get(f"/incidents/{rows[0]['incident_id']}").json()
    assert detail["meaning"].startswith("Investigate") and isinstance(detail["events"], list)
    assert client.get("/incidents/does-not-exist").status_code == 404
    assert client.get("/incidents", params={"status": "bogus"}).status_code == 422


def test_workflow_through_the_api_is_checked_and_audited(client: TestClient):
    incident_id = _first_incident(client)
    url = f"/incidents/{incident_id}"
    skip = client.patch(url, json={"status": "closed", "outcome": "leak_confirmed"})
    assert skip.status_code == 409  # cannot jump from NEW to CLOSED
    assert client.get(url).json()["status"] == "new"  # nothing changed

    assert client.patch(url, json={"status": "acknowledged", "actor": "crew lead"}).status_code == 200
    assert client.patch(url, json={"status": "field_check", "note": "crew sent"}).status_code == 200
    assert client.patch(url, json={"status": "closed"}).status_code == 409  # outcome required
    closed = client.patch(url, json={"status": "closed", "outcome": "no_leak_found"}).json()
    assert closed["status"] == IncidentStatus.CLOSED.value and closed["outcome"] == "no_leak_found"
    moves = [e["to_status"] for e in closed["events"]]
    assert moves == ["new", "acknowledged", "field_check", "closed"]  # opened by scoring, then 3 steps
    assert closed["events"][1]["actor"] == "crew lead"
    assert client.patch(url, json={"status": "acknowledged"}).status_code == 409  # closed is final


def test_unknown_incident_and_bad_values(client: TestClient):
    assert client.patch("/incidents/nope", json={"status": "acknowledged"}).status_code == 404
    incident_id = _first_incident(client)
    assert client.patch(f"/incidents/{incident_id}", json={"status": "fixed"}).status_code == 422


def test_latest_run_and_data_quality(client: TestClient):
    run = client.get("/runs/latest").json()
    assert run["kind"] in {"ingest", "score"} and run["settings_fingerprint"]
    assert isinstance(client.get("/data-quality").json(), list)


# --- Shared API key (hosted mode, docs/DEPLOY.md) ---------------------------------------


def test_api_key_guards_everything_but_root_and_health(client: TestClient, monkeypatch):
    monkeypatch.setenv(api.KEY_ENV_VAR, "test-key-not-secret")
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200
    for path in ("/zones", "/incidents", "/data-quality", "/runs/latest"):
        missing = client.get(path)
        assert missing.status_code == 401, path
        assert "API key" in missing.json()["detail"]
        assert client.get(path, headers={api.KEY_HEADER: "wrong"}).status_code == 401, path
        assert client.get(path, headers={api.KEY_HEADER: "test-key-not-secret"}).status_code == 200


def test_api_key_blocks_workflow_changes_without_the_key(client: TestClient, monkeypatch):
    incident_id = _first_incident(client)
    monkeypatch.setenv(api.KEY_ENV_VAR, "test-key-not-secret")
    blocked = client.patch(f"/incidents/{incident_id}", json={"status": "acknowledged"})
    assert blocked.status_code == 401
    assert (
        client.get(f"/incidents/{incident_id}", headers={api.KEY_HEADER: "test-key-not-secret"}).json()[
            "status"
        ]
        == "new"
    )
