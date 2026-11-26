# Prompt for the Cursor agent: build Phases D and E of AquaWatch

Paste everything below the line into Cursor (Agent mode), or run it headless with
`.\scripts\cursor_agent.ps1 -p "$(Get-Content docs\prompts\cursor-phase-d-e.md -Raw)"`.
Work through it one step per session, and review each step's diff before starting the next.

---

You are continuing **AquaWatch Jamaica**, a Python research prototype that flags unusual zone-level water flow and pressure for a human to investigate. Phases A, B and C of `docs/BUILD_GUIDE.md` are done. Your job is **Phase D (service and workflow)** and then **Phase E (operate and pilot)**, one step at a time.

## Read these first, and follow them exactly
1. `AGENTS.md`: scope, the seven hard rules and the definition of done. These override anything in this prompt.
2. `docs/BUILD_GUIDE.md`: sections D1–D4 and E1–E5 give the "why / do / done when" for each step, and the Progress table at the top says what exists.
3. `docs/DATA_PLATFORM.md` and `docs/MODEL_CARD.md`: how the store, the scoring job and the detectors work today.
4. `docs/adr/`: decisions already made. Add a new ADR for every decision marked 🧭 in the guide.

## Where the code is
- **Start from the local branch `phase-c/data-platform`.** It contains every phase so far. Create one new branch per step from the previous step's branch, for example `phase-d/d1-incident-workflow`, then `phase-d/d2-api`, and so on.
- The package is `src/aquawatch/`. Key modules:
  - `repository.py` (all SQL; SQLite, migrations in `migrations/`)
  - `domain.py` (`Incident`, `IncidentStatus`, `Outcome`, `RunInfo`)
  - `scoring.py` (hourly job), `ingest.py`, `pipeline.py` (`prepare`, `score_all_methods`)
  - `detectors.py` (`REGISTRY`), `settings.py` + `configs/default.toml` (typed settings)
  - `errors.py` (`DataError` for user and data problems), `cli.py` (the `aquawatch` command)
- The Streamlit app is `app.py`. Tests are in `tests/`, including `tests/test_golden_results.py`, which must keep passing unless a result change is intended and explained.

## Steps, in order (one branch and one PR-sized change each)
**D1: Incident workflow.**
- Implement the state machine `NEW -> ACKNOWLEDGED -> FIELD_CHECK -> CLOSED(outcome)` in a new `src/aquawatch/workflow.py`, using `IncidentStatus` and `Outcome` from `domain.py`.
- Every transition writes an `incident_events` row with actor, time and note, through `repository.py`. Illegal transitions raise a clear error.
- Closing requires an `Outcome`. Add a `field_outcomes` view (a migration `0002_...sql`) that exposes closed incidents as labels for future evaluation.
- Add CLI commands `aquawatch incidents list|show|ack|check|close`.
- The scoring job must still never change a status (there is already a test for this; keep it).

**D2: API.**
- Use FastAPI and uvicorn in `services/api/`.
- Endpoints:
  - `GET /health`, which includes data freshness per zone
  - `GET /zones`
  - `GET /zones/{zone}/readings?from&to`
  - `GET /incidents?status=`
  - `GET /incidents/{id}`
  - `PATCH /incidents/{id}`, which moves the status and outcome through `workflow.py`
  - `GET /runs/latest`
- Authenticate with an API key read from the environment (`AQUAWATCH_API_KEY` in `.env`). Never hard-code it or log it.
- Keep the API thin: it calls the repository and the workflow, never the detectors.
- Test every endpoint with FastAPI's `TestClient`, including authentication failures and illegal transitions.

**D3: The app reads from the API.**
- Split `app.py` into a **live view** (zones, incidents, acknowledge and close buttons that call the API) and the existing **research view** (evaluation, chart, Insights).
- The live view must compute nothing itself.
- Keep the simulated-data banner and the "investigate, not confirmed" wording.

**D4: Notifications.**
- Add a `Notifier` interface with a `ConsoleNotifier` (the default, a dry run) and an `EmailNotifier` (SMTP settings from the environment).
- Send a daily digest, plus immediate alerts only for high-priority incidents.
- Enforce an alert budget per zone per day (`[notify]` settings).
- 🧭 Write an ADR on channels and cost. WhatsApp and SMS charge per message; see `reports/AquaWatch industry readiness.md`, but do not edit that report.

**E1: Containers.**
- A uv-based `Dockerfile` that runs as a non-root user.
- `docker-compose.yml` with `api`, `worker` (runs `aquawatch score` hourly) and `dashboard`. Configure everything through environment variables, and keep secrets only in `.env`, never in an image.

**E2: Observability.**
- Structured JSON logs with the run id on every line.
- Metrics on `/health`: data freshness per zone, alarms and incidents per day, scoring duration, data-quality issues.
- Sensor-health and data-quality problems must stay separate from leak incidents.

**E3: Model registry.**
- Save the fitted detector per scoring run with skops into `models/registry/<version>/`, plus metadata (settings fingerprint, training window, code version).
- Make the scoring job reuse a saved model until the retrain policy (`[scoring]` settings) says to refit.
- Support champion/challenger: the challenger scores in shadow, and promotion is a one-line config change.
- Every stored alarm should reference a model version.

**E4: Security and governance.** Write `docs/SECURITY.md`:
- a one-way, read-only data-flow diagram
- IEC 62443 zones and conduits
- a NIST CSF 2.0 control mapping
- data retention
- least-privilege API keys

Note clearly that the data-sharing agreement and NDA need a lawyer.

**E5: Pilot runbook.** Write `docs/PILOT_RUNBOOK.md` covering:
- an offline back-test against an NWC repair log
- at least 8 weeks of shadow mode
- live alerts to one NWC contact
- exit criteria agreed in advance: precision of field-checked alerts, lead time, false alarms per zone-week

## Rules for how you work
- **Stop and ask the person before:**
  - adding any dependency. FastAPI, uvicorn, Docker tooling and email libraries all need approval, and `.cursor/cli.json` blocks you from editing `pyproject.toml`, `requirements*.txt` and `uv.lock`, so ask the person to add them.
  - changing CI or `configs/default.toml` thresholds
  - deleting files
  - touching git history
- **Write the "done when" check as a test first**, then the code.
- **Before saying a step is done, run** `python -m ruff check .`, `python -m ruff format --check .`, `python -m mypy` and `python -m pytest -q --cov` (coverage must stay at least 80%). All must pass. Report what you ran and the results.
- **Never use leak labels for training or thresholds.** Never connect to or control a real utility system. Never read, print or commit `.env` or any key. Never weaken a test to make it pass.
- **Keep the architecture:** detection code stays pure, I/O stays at the edges, and all SQL stays in `repository.py`. Every schema change is a new numbered migration. Use `DataError` for problems with the user's input or data.
- **Update the docs in every step:** the build guide's Progress table, `AGENTS.md` (commands and "Where things are"), the README, and a new or updated doc for the step.
- **Do not commit or push.** End each step with a summary of what changed, what you ran, and anything you could not verify. The person reviews the diff and commits.

Start with **D1**. First, read the files listed above and reply with a short plan for D1: files, migration, tests, and the CLI commands you will add. Wait for approval before writing code.
