# Running AquaWatch as a service: store, ingestion and the scoring job

Phase C of the [build guide](BUILD_GUIDE.md). This takes AquaWatch from "evaluate a CSV" to "keep a store up to date and raise incidents every hour". It stays **read-only**: data comes in as exports and nothing is ever sent to the utility's systems.

## Commands
```bash
aquawatch db                              # create or migrate the store (data/aquawatch.db)
aquawatch ingest exports/                 # load CSV exports (files or folders); safe to repeat
aquawatch replay --dataset intermittent --until "2026-07-31 00:00"   # fake live feed from a simulation
aquawatch replay --dataset intermittent --hours 24                   # ...and 24 more hours
aquawatch score                           # score new hours, update incidents (run this hourly)
aquawatch status                          # freshness per zone, incidents, data-quality issues, runs
aquawatch incidents list|show|ack|check|close   # crew workflow (build guide D1)
```
Every command takes `--db PATH` to use another store. Settings are in `[database]` and `[scoring]` in `configs/default.toml`.

## What each step does
- **Ingest** (`src/aquawatch/ingest.py`):
  - validates the file with the same schema as everything else
  - **upserts** by (zone, hour), so re-loading a file changes nothing and a corrected file replaces the old values
  - records **data-quality issues**: gaps (missing hours) and flat-lines (6 or more identical hours, ignoring known supply cuts)
  - drops leak labels if the file has any
- **Score** (`src/aquawatch/scoring.py`):
  1. finds the hours the chosen detector has not scored yet (default: the vote)
  2. fits it on up to 56 days of history before them, without labels, with supply cuts and suspect readings handled
  3. stores the alarm hours
  4. rebuilds incidents over the last 7 days from stored and new alarms: new ones open as `new`, ongoing ones are extended and keep their id, and a crew's status is never changed
  5. records the run with its window, settings fingerprint and code version

  With no new hours it does nothing.

## Scheduling the job (hourly)
Windows Task Scheduler (run as the project folder):
```powershell
schtasks /Create /SC HOURLY /TN "AquaWatch score" /TR "cmd /c cd /d C:\path\to\AquaWatch && python -m aquawatch.cli score >> logs\score.log 2>&1"
```
Linux or macOS cron:
```bash
5 * * * * cd /path/to/AquaWatch && python -m aquawatch.cli score >> logs/score.log 2>&1
```

## Known limits
- The detector is **refitted on every run** from the latest history window. Results therefore differ slightly from scoring the same data in one go: in a 5-day test, 629 against 644 alarm hours. Saving and reusing a fitted model is step E3 (model registry).
- An incident that started before the training window (56 days) cannot be rebuilt and would reappear under a new id. No realistic leak runs that long unnoticed.
- SQLite allows one writer at a time, so run one scoring job at a time. See [ADR 0003](adr/0003-sqlite-operational-store.md).
- The crew workflow is step D1 (`aquawatch.workflow`): `NEW → ACKNOWLEDGED → FIELD_CHECK → CLOSED(outcome)`.
  Scoring never changes status, and it does not rewrite metrics on CLOSED incidents (so `field_outcomes`
  stays stable). Every transition writes an `incident_events` row (close notes include the outcome).
  Closed rows with an outcome appear in the `field_outcomes` view (migration `0002_field_outcomes.sql`).

  ```bash
  aquawatch incidents list --status new
  aquawatch incidents ack   <incident_id> --actor crew-a --note "seen"
  aquawatch incidents check <incident_id> --actor crew-a
  aquawatch incidents close <incident_id> --outcome no_leak_found --actor crew-a
  ```
