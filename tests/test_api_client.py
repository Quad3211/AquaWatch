"""Tests for the dashboard's API client and the "Live warnings" tab (build guide D3)."""

from __future__ import annotations

import io
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from aquawatch import api_client
from aquawatch.api_client import NEXT_STEP, ApiClient, ApiError, ApiUnavailable, base_url

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------ client alone


def test_base_url_from_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(api_client.URL_ENV_VAR, raising=False)
    assert base_url() == api_client.DEFAULT_URL
    monkeypatch.setenv(api_client.URL_ENV_VAR, "http://api:8000/")
    assert base_url() == "http://api:8000"


def test_unreachable_api_is_reported_as_unavailable():
    # Port 9 (discard) is closed on a normal machine: the connection is refused at once.
    with pytest.raises(ApiUnavailable, match="No answer"):
        ApiClient("http://127.0.0.1:9", timeout=2).health()


def test_http_error_keeps_status_and_detail(monkeypatch: pytest.MonkeyPatch):
    def refuse(request: Any, timeout: float) -> Any:
        body = io.BytesIO(b'{"detail": "Incident x is closed; cannot move to acknowledged"}')
        raise urllib.error.HTTPError(request.full_url, 409, "Conflict", {}, body)  # type: ignore[arg-type]

    monkeypatch.setattr(api_client.urllib.request, "urlopen", refuse)
    with pytest.raises(ApiError) as caught:
        ApiClient("http://example.test").transition("x", "acknowledged")
    assert caught.value.status == 409 and "cannot move" in caught.value.detail


def test_validation_errors_are_joined(monkeypatch: pytest.MonkeyPatch):
    def invalid(request: Any, timeout: float) -> Any:
        body = io.BytesIO(b'{"detail": [{"msg": "bad status"}, {"msg": "bad outcome"}]}')
        raise urllib.error.HTTPError(request.full_url, 422, "Unprocessable", {}, body)  # type: ignore[arg-type]

    monkeypatch.setattr(api_client.urllib.request, "urlopen", invalid)
    with pytest.raises(ApiError, match="bad status; bad outcome"):
        ApiClient("http://example.test").incidents("nope")


def test_next_step_follows_the_workflow():
    from aquawatch.workflow import TRANSITIONS

    for status, (to_status, _label) in NEXT_STEP.items():
        assert to_status in TRANSITIONS[type(to_status)(status)]
    assert "closed" not in NEXT_STEP


# ------------------------------------------------------- client against the real API

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from aquawatch import api  # noqa: E402
from aquawatch.ingest import replay  # noqa: E402
from aquawatch.repository import Database  # noqa: E402
from aquawatch.scoring import score_new_hours  # noqa: E402


@pytest.fixture()
def store(tmp_path: Path) -> Path:
    path = tmp_path / "store.db"
    with Database(path) as db:
        replay(db, "simulated", until="2026-07-31 00:00")
        assert score_new_hours(db).incidents_created > 0
    return path


@pytest.fixture()
def bridged(store: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Send ApiClient requests to the real API app in-process (no network, no server)."""
    monkeypatch.setattr(api, "DB_PATH", store)
    test_client = TestClient(api.app)

    def request(self: ApiClient, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        response = test_client.request(method, path, json=body)
        if response.status_code >= 400:
            raise ApiError(response.status_code, str(response.json().get("detail")))
        return response.json()

    monkeypatch.setattr(ApiClient, "_request", request)
    return test_client


def test_client_walks_an_incident_to_closed(bridged: TestClient):
    client = ApiClient("http://bridge.test")
    assert client.health()["status"] == "ok"
    incident_id = client.incidents("new")[0]["incident_id"]
    for status in ("acknowledged", "field_check"):
        assert client.transition(incident_id, status, actor="Crew 4")["status"] == status
    closed = client.transition(incident_id, "closed", outcome="no_leak_found", note="valve was open")
    assert closed["status"] == "closed" and closed["outcome"] == "no_leak_found"
    assert [e["to_status"] for e in closed["events"]][-3:] == ["acknowledged", "field_check", "closed"]
    with pytest.raises(ApiError) as caught:
        client.transition(incident_id, "acknowledged")
    assert caught.value.status == 409


# ------------------------------------------------------------------ the app tab


def _live_tab(at: Any) -> Any:
    return next(t for t in at.tabs if "Live warnings" in t.label)


def test_live_tab_explains_when_the_api_is_down(monkeypatch: pytest.MonkeyPatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv(api_client.URL_ENV_VAR, "http://127.0.0.1:9")
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300).run()
    assert not at.exception
    tab = _live_tab(at)
    assert any("aquawatch serve" in i.value for i in tab.info)
    # The overview map uses the illustrative positions and says they are made up.
    assert any("Made-up positions" in c.value for c in at.caption)


def test_live_tab_moves_a_warning_through_the_api(bridged: TestClient, monkeypatch: pytest.MonkeyPatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv(api_client.URL_ENV_VAR, "http://bridge.test")
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300).run()
    assert not at.exception
    tab = _live_tab(at)
    picked = tab.selectbox(key="live_pick").value
    assert bridged.get(f"/incidents/{picked}").json()["status"] == "new"

    tab.text_input[0].set_value("Crew 7")
    next(b for b in tab.button if b.label == "Acknowledge").click().run()
    assert not at.exception
    assert any("Saved: Acknowledged" in s.value for s in _live_tab(at).success)

    after = bridged.get(f"/incidents/{picked}").json()
    assert after["status"] == "acknowledged"
    assert after["events"][-1]["actor"] == "Crew 7"


def test_client_sends_the_api_key_when_set(monkeypatch):
    seen: dict[str, str | None] = {}

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self) -> bytes:
            return b"{}"

    def fake_urlopen(request, timeout):
        seen["key"] = request.get_header("X-api-key")
        return _Response()

    monkeypatch.setattr(api_client.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv(api_client.KEY_ENV_VAR, "test-key-not-secret")
    api_client.ApiClient("http://example.invalid").health()
    assert seen["key"] == "test-key-not-secret"

    monkeypatch.delenv(api_client.KEY_ENV_VAR)
    api_client.ApiClient("http://example.invalid").health()
    assert seen["key"] is None
