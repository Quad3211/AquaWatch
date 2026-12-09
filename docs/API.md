# AquaWatch API (build guide D2)

A small REST API over the AquaWatch store, so other tools (a utility dashboard, a crew app, a report) can read the results without touching the database. It is **read-only analytics**: it never runs detection and never writes to, controls or connects to any operational system. Its only writes are incident status changes in AquaWatch's own store, and those go through the checked, audited workflow (`src/aquawatch/workflow.py`).

> **No logins.** This is a student submission, so authentication (build guide E4) is deliberately left out. The API therefore listens on **this computer only** by default (`127.0.0.1`), and docker-compose publishes it on `127.0.0.1` only. Add authentication before exposing it to any network.

## Run it

```powershell
pip install -e ".[api]"
aquawatch replay --dataset simulated --until "2026-07-31 00:00"
aquawatch score
aquawatch serve
```

Then open http://127.0.0.1:8000/docs for the interactive documentation (generated from the code), or http://127.0.0.1:8000/health.

Options: `aquawatch serve --port 8080 --db path/to/store.db`. `--host 0.0.0.0` makes it reachable from other computers and prints a warning; only use it inside a container or a trusted network.

## Endpoints

| Method and path | What it returns |
|---|---|
| `GET /` | Name, the honesty notice, links |
| `GET /health` | `ok`, `degraded` or `empty`; newest reading; per-zone `hours_behind`; `stale_zones` (more than `[api] stale_after_hours` behind the newest zone); open incidents |
| `GET /zones` | Every zone with its number of readings and first/last timestamp |
| `GET /zones/{zone}/readings?start=&end=` | Hourly flow and pressure for one zone (at most `[api] max_readings` rows; `truncated` says if more exist) |
| `GET /incidents?status=` | Incidents, largest estimated extra water first; optional filter `new`, `acknowledged`, `field_check`, `closed` |
| `GET /incidents/{id}` | One incident with its full audit trail (`events`) and `"meaning": "Investigate this pattern; it is not a confirmed leak."` |
| `PATCH /incidents/{id}` | Move one step through the workflow: body `{"status": "...", "outcome": "...", "actor": "...", "note": "..."}` |
| `GET /data-quality` | Gaps and flat-lined meters found at ingestion (never reported as leaks) |
| `GET /runs/latest` | The last ingest or scoring run: data range, settings fingerprint, code version |

### The workflow over the API

`NEW → ACKNOWLEDGED → FIELD_CHECK → CLOSED(outcome)`, one step at a time. Closing needs an outcome: `leak_confirmed`, `no_leak_found`, `data_issue`, `planned_work` or `theft_suspected`. These outcomes are the only real labels a utility will ever have, so they are what a pilot would evaluate against.

| Response | Meaning |
|---|---|
| `200` | Done; returns the updated incident with its audit trail |
| `404` | Unknown incident or zone |
| `409` | Not allowed (for example NEW → CLOSED, closing without an outcome, or changing a closed incident). Nothing is changed. |
| `422` | Invalid value (unknown status, end before start) |

Example (PowerShell):

```powershell
Invoke-RestMethod -Method Patch -Uri http://127.0.0.1:8000/incidents/<id> -ContentType application/json -Body '{"status": "acknowledged", "actor": "crew lead"}'
```

## Settings

`[api]` in `configs/default.toml` (not part of the results fingerprint):

| Setting | Default | Meaning |
|---|---|---|
| `stale_after_hours` | 3 | `/health` lists a zone as stale when it is this many hours behind the newest zone |
| `max_readings` | 20000 | Most rows one readings request returns |

The store path comes from `[database] path`, `AQUAWATCH__DATABASE__PATH`, or `aquawatch serve --db`.

**Shared API key (hosted mode).** If `AQUAWATCH_API_KEY` is set, every endpoint except `/` and
`/health` answers 401 unless the request sends that value in the `X-API-Key` header (compared in
constant time). Not set means no check, which is the local default. The dashboard's client sends the
key when the same variable is set on its side. Hosting steps: [DEPLOY.md](DEPLOY.md).

## The dashboard's live view (D3)

The app's **Live warnings** tab is the live view: it computes nothing itself and only shows what the API returns.

- Health strip: whether every area's data is fresh (`/health`), how many warnings are open, and the newest reading.
- Warnings table, filtered by status (open, new, acknowledged, crew checking, closed).
- One warning in detail: the plain reason, "investigate, not confirmed", and the audit trail.
- One button for the next allowed step (Acknowledge → Send a crew to check → Close with an outcome), with a name and a note. It sends `PATCH /incidents/{id}`; if the API refuses (409, for example someone else already moved it), the tab says so and nothing changes.

The address comes from `AQUAWATCH_API_URL` (default `http://127.0.0.1:8000`; docker-compose sets `http://api:8000`). The client is `src/aquawatch/api_client.py` and uses only the standard library. If the API is not running, the tab says how to start it and every other tab keeps working.

## Tests

`tests/test_api_client.py` covers the dashboard client and the Live warnings tab (API down, and a warning acknowledged through the tab). `tests/test_api.py` covers every endpoint and the shared API key, including unknown ids, invalid values, a zone that stops reporting, and illegal workflow moves (which must change nothing).

## Not built (next steps)

- **Authentication and roles** (build guide E4): required before any real use. The shared API key
  only keeps strangers out of a hosted demo; it does not say who made a change.
- **Notifications** (D4): email/SMS digests with an alert budget.
