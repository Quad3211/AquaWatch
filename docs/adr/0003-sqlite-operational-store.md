# ADR 0003: SQLite for the operational store, behind a repository layer

**Status:** accepted (build guide step C1)

## Context
Phase C needs somewhere to keep readings, data-quality issues, alarms, incidents and run records between scoring runs. The guide suggested DuckDB (a single file) or PostgreSQL + TimescaleDB (a server). Both are new dependencies, and `AGENTS.md` asks the team to agree on those first. Data volumes are small: a pilot of 5–20 DMAs at hourly resolution is about 175,000 rows per year.

## Decision
- Use **SQLite**, which is part of the Python standard library, in one file. The path is `[database] path`, default `data/aquawatch.db`, and the file is gitignored.
- **Keep all SQL in `src/aquawatch/repository.py`.** The detection core never imports SQL.
- **Schema changes are numbered files** in `src/aquawatch/migrations/`, applied in order when the store is opened and recorded in `schema_version`.
- **Only what a utility would send is stored:** readings, an optional supply schedule and the records AquaWatch derives from them. **No leak labels**, because those exist only in simulated data, for evaluation.

## Consequences
- There is no server to run or secure, and the store copies like any file. Good for a student team and for offline demos.
- SQLite allows one writer at a time, which is fine for an hourly job plus a few readers. A multi-user pilot with an API and several workers should move to PostgreSQL. Only `repository.py` and the SQL in `migrations/` would change, and the repository tests define the expected behaviour.
- Timestamps are stored as `YYYY-MM-DD HH:MM:SS` text in local time. That is simple and sorts correctly, but daylight saving would need care (Jamaica has none).
