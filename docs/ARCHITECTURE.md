# AquaWatch architecture

**Owner:** Nathanael Coote (Team Lead)  
**Status:** research prototype — single package + Streamlit + optional SQLite store. No microservices, no SCADA write path.

## One-sentence model

Zone-hour CSV (or SQLite readings) → label-free expected-flow profile → registered detectors (`fit` / `score` / `alarms`) → event-level metrics and ranked investigation incidents → Streamlit / CLI / optional hourly job.

## Current runtime flow

```text
data/*.csv  or  aquawatch ingest → SQLite (data/aquawatch.db)
        │
        ▼
src/aquawatch/data_loader.py + schema.py     load, validate, chronological split
        │
        ▼
src/aquawatch/model.py                       zone × day-type × hour profile + deviations
        │
        ├─ supply.py                         mask lock-offs + refill hours
        ├─ sensor_health.py                  flag dead/flat meters (not leak alarms)
        │
        ▼
src/aquawatch/pipeline.py                    one path for every detector
        │
        ▼
src/aquawatch/detectors.py REGISTRY
   Flow rule | Flow+pressure | Night flow | CUSUM
   Isolation Forest (+ persistence, + neighbours)
   Vote (k of 4)
        │
        ├─► alerts.py / workflow.py          incidents + crew state machine
        ├─► metrics.py / report.py           event-level scorecard
        └─► app.py | aquawatch CLI | score job
```

Optional Explain / Ask AquaWatch: `plain_report.py` → `assistant.py` + `rag.py` + `llm.py` (Grok; no detection).

## Module seams (keep stable)

| Module | Responsibility | Must not do |
|---|---|---|
| `data_loader` / `schema` | Load and validate readings | Train models |
| `model` | Profiles, deviations, Isolation Forest fit/save (skops) | Render UI; read leak labels for training |
| `baseline` | Rule / MNF / CUSUM score functions | Use leak labels as features |
| `detectors` | `REGISTRY`, `fit` / `score` / `alarms` | Bypass the pipeline |
| `pipeline` | Shared scoring path | Own UI widgets |
| `supply` / `sensor_health` | Mask ops / flag meters | Raise leak alarms on dead meters |
| `metrics` / `report` | Event-level evaluation | Tune thresholds on the test window |
| `alerts` / `workflow` | Incidents and NEW→…→CLOSED | Confirm leaks |
| `repository` / migrations | All SQL for the operational store | Embed detection math |
| `app.py` | Streamlit client of `src/` | Duplicate detector logic |
| `assistant` / `rag` / `llm` | Chat and optional rewrites | Detect leaks or invent metrics |

## Design rules

1. **Labels are evaluation-only** — `simulated_leak_label` / `simulated_event_id` never train. Enforced by tests.
2. **Chronological split** — no future readings in the training profile.
3. **Thresholds fixed in advance** — `configs/default.toml`; walk-forward tunes on validation only ([ADR 0002](adr/0002-label-free-threshold-tuning.md)).
4. **UI and chat are clients of `src/`** — detection stays testable without Streamlit.
5. **Alert language** — investigate / review, never “leak confirmed.”
6. **Read-only analytics** — never connect to or control real utility systems.
7. **Models via skops** — do not commit pickle/joblib under `models/`.

## Settings and versioning

- Typed settings: `src/aquawatch/settings.py` ← `configs/default.toml` (+ `AQUAWATCH__*` overrides). See [THRESHOLDS.md](THRESHOLDS.md) and [ADR 0001](adr/0001-settings-format.md).
- Every evaluate/config print includes a settings fingerprint and git version.
- Operational store: [DATA_PLATFORM.md](DATA_PLATFORM.md), [ADR 0003](adr/0003-sqlite-operational-store.md).

## Staged evolution

| Stage | What ships | Research focus |
|---|---|---|
| **0 (now)** | Package + detectors + Streamlit + evaluate/ablation + sim + benchmarks + SQLite path | Honest event metrics; supply masking; IF vs rules |
| **1** | Polished demo / explain / investigation brief | Alert UX; false-alarm cost |
| **D–E** | API, Docker, pilot runbook ([BUILD_GUIDE.md](BUILD_GUIDE.md)) | Shadow-mode ops; not live control |

## Team ownership of layers

- **Data & Model:** Nickel + Nicholas (`data_loader`, `baseline`, `model`, `detectors`, `metrics`, `simulate`)
- **Interface:** Jason + Romaro (`app.py`, charts, pretend-leak, plain wording)
- **Test & present:** Mahatma (checklist + live demo)
- **Integrate / scope:** Nathanael (docs, README, GitHub, gates, `AGENTS.md`)
