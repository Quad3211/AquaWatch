"""Small client the dashboard uses to talk to the AquaWatch API (build guide D3).

Standard library only (``urllib``), so the dashboard needs no extra install. The
API address comes from ``AQUAWATCH_API_URL`` (default ``http://127.0.0.1:8000``).
If ``AQUAWATCH_API_KEY`` is set (hosted API), it is sent in the ``X-API-Key`` header.

Two kinds of failure are kept apart so the app can explain them plainly:

* :class:`ApiUnavailable`: nothing answered (API not started, wrong address);
* :class:`ApiError`: the API answered with an error, e.g. 409 for a workflow
  step that is not allowed, or 404 for an unknown incident.

Like the API, this never touches an operational system: it only reads the
AquaWatch store and moves incidents through AquaWatch's own workflow.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from aquawatch.domain import IncidentStatus

DEFAULT_URL = "http://127.0.0.1:8000"
URL_ENV_VAR = "AQUAWATCH_API_URL"
KEY_ENV_VAR = "AQUAWATCH_API_KEY"
TIMEOUT_SECONDS = 5.0

# The one next step a crew can take from each status, and the button wording.
NEXT_STEP: dict[str, tuple[IncidentStatus, str]] = {
    IncidentStatus.NEW.value: (IncidentStatus.ACKNOWLEDGED, "Acknowledge"),
    IncidentStatus.ACKNOWLEDGED.value: (IncidentStatus.FIELD_CHECK, "Send a crew to check"),
    IncidentStatus.FIELD_CHECK.value: (IncidentStatus.CLOSED, "Close with an outcome"),
}


class ApiUnavailable(Exception):
    """The API did not answer (not running, wrong address, or timed out)."""


class ApiError(Exception):
    """The API answered with an error status."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"{status}: {detail}")
        self.status = status
        self.detail = detail


def base_url() -> str:
    """API address from ``AQUAWATCH_API_URL``, without a trailing slash."""
    return (os.environ.get(URL_ENV_VAR) or DEFAULT_URL).rstrip("/")


class ApiClient:
    """Thin JSON client for the endpoints the dashboard needs."""

    def __init__(self, url: str | None = None, timeout: float = TIMEOUT_SECONDS) -> None:
        self.url = (url or base_url()).rstrip("/")
        self.timeout = timeout

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        key = os.environ.get(KEY_ENV_VAR, "")
        if key:
            headers["X-API-Key"] = key
        request = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ApiError(exc.code, _detail(exc)) from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            raise ApiUnavailable(f"No answer from the AquaWatch API at {self.url}") from exc

    def health(self) -> dict[str, Any]:
        result: dict[str, Any] = self._request("GET", "/health")
        return result

    def incidents(self, status: str | None = None) -> list[dict[str, Any]]:
        query = "" if not status else "?" + urllib.parse.urlencode({"status": status})
        result: list[dict[str, Any]] = self._request("GET", "/incidents" + query)
        return result

    def incident(self, incident_id: str) -> dict[str, Any]:
        path = "/incidents/" + urllib.parse.quote(incident_id, safe="")
        result: dict[str, Any] = self._request("GET", path)
        return result

    def transition(
        self,
        incident_id: str,
        status: str,
        *,
        outcome: str | None = None,
        actor: str = "crew",
        note: str = "",
    ) -> dict[str, Any]:
        body = {"status": status, "outcome": outcome, "actor": actor or "crew", "note": note}
        path = "/incidents/" + urllib.parse.quote(incident_id, safe="")
        result: dict[str, Any] = self._request("PATCH", path, body)
        return result


def _detail(exc: urllib.error.HTTPError) -> str:
    """The API's ``detail`` message if there is one, else the HTTP reason."""
    try:
        payload = json.loads(exc.read().decode("utf-8"))
    except (ValueError, OSError):
        return str(exc.reason)
    detail = payload.get("detail") if isinstance(payload, dict) else None
    if isinstance(detail, list):  # FastAPI validation errors
        messages = [str(item.get("msg", item)) for item in detail if isinstance(item, dict)]
        return "; ".join(messages) or str(detail)
    return str(detail or exc.reason)


__all__ = [
    "DEFAULT_URL",
    "NEXT_STEP",
    "URL_ENV_VAR",
    "ApiClient",
    "ApiError",
    "ApiUnavailable",
    "base_url",
]
