# AquaWatch Jamaica — Group 13

Phase 1 **test product** for the Smart Caribbean Utilities pitch: load zone flow/pressure readings, compare a simple rule to Isolation Forest, and show explainable investigation alerts.

**GitHub:** https://github.com/Quad3211/AquaWatch  
**Project board:** https://github.com/users/Quad3211/projects/1  
**Clone:** `git clone git@github.com:Quad3211/AquaWatch.git`

> Synthetic demonstration data only. Not endorsed by NWC, Miya Jamaica, or any named organisation. An alert means **investigate this pattern**, not **a leak is confirmed**.

## Stage 0 status (Team Lead)

- [x] Phase 1 scope locked — see [docs/STAGE0_SCOPE.md](docs/STAGE0_SCOPE.md)
- [x] Architecture documented — see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · docs map: [docs/INDEX.md](docs/INDEX.md)
- [x] Work split assigned — see [TEAM_WORK_SPLIT.md](TEAM_WORK_SPLIT.md)
- [x] Blocker log started — see [docs/BLOCKERS.md](docs/BLOCKERS.md)
- [x] Guide gap checklist — see [docs/GUIDE_GAP_CHECKLIST.md](docs/GUIDE_GAP_CHECKLIST.md)
- [x] Research log template — see [docs/research_log.md](docs/research_log.md)
- [x] Contribution log — see [docs/CONTRIBUTION_LOG.md](docs/CONTRIBUTION_LOG.md)
- [x] Install / evaluate / Streamlit path verified
- [x] Repository connected to GitHub

## Quick start

```bash
git clone git@github.com:Quad3211/AquaWatch.git
cd AquaWatch
pip install -r requirements.txt     # also installs the aquawatch package (editable)
aquawatch evaluate                  # or: python -m aquawatch.cli evaluate
aquawatch train                     # Isolation Forest + precomputed demo scores under models/
# or just the scores: aquawatch demo prepare
python -m streamlit run app.py
aquawatch demo check                # fresh-clone / presentation-laptop safety check
```

Run the install from the repository root: `-e .` in `requirements.txt` installs *this* folder in editable mode, which the package needs (settings in `configs/`, data in `data/` and models in `models/` are found relative to the repository). A non-editable `pip install .` is not supported.

If `aquawatch` or `streamlit` is not recognized (the Python Scripts folder may not be on PATH), use `python -m aquawatch.cli` and `python -m streamlit` instead.

`aquawatch train` writes `models/isolation_forest.skops`, `model_metadata.json`, and `models/demo_scored_*.csv` (+ JSON sidecars). Model files are generated, not committed (pickle/joblib files can run code when loaded). When the sidecar matches the data and settings, the app loads saved scores; otherwise it trains live and says so in the sidebar.

On a fresh clone and on the presentation laptop, run `aquawatch demo check` (or `python scripts/demo_check.py`) before you go on stage.

Optional checks (development tools: `pip install -r requirements-dev.txt`, or `uv sync`):

```bash
python -m pytest -v
```

## Results (held-out, simulated)

From `aquawatch evaluate --dataset simulated` (chronological split, 21 held-out leaks, event-level with 95% CIs and a same-budget random baseline):

| Method | Leaks caught (recall) | Real ÷ judged alarms (precision) | False alarms / zone-week | Alarm density / zone-week |
|---|---|---|---|---|
| Flow + pressure rule | 19/21 | 137/154 | 0.4 | 3.6 |
| Night flow (MNF, lagged baseline) | 21/21 | 48/50 | 0.0 | 1.2 |
| CUSUM on flow | 21/21 | 22/37 | 0.4 | 0.9 |
| Isolation Forest | 18/21 | 128/167 | 0.9 | 3.9 |
| Vote (k of 4) | 21/21 | 24/46 | 0.5 | 1.1 |
| Random (same budget as AI) | 18/21 | 35/161 | 2.9 | 3.8 |

**Verdict on this simulated data:** the Isolation Forest did **not** beat the simple Flow + pressure rule (similar leaks caught, more false alarms and higher alarm density). Long leaks make “caught” easy; precision and density are where the methods differ. The vote caught 21/21 with about 0.5 false alarms per zone-week. Re-run `aquawatch evaluate --dataset simulated` after any detection change and update this table if the numbers move.

### Industry metrics (ILI / NRW) and LDIM
- `aquawatch nrw` prints illustrative IWA NRW / UARL / ILI planning numbers (demo defaults or your CSV volumes) — planning language only, not “water saved”.
- Night flow uses a lagged night baseline so a new leak cannot enter its own reference; CUSUM can hold across supply-masked hours and exposes a design ARL0 helper (`aquawatch config --cusum-arl0`).
- `aquawatch ldim` runs LDIMMethodBase-compatible wrappers on prepared BattLeDIM or LeakDB data (upstream `ldimbenchmark` cannot be co-installed today because of pandas/WNTR pins; see `docs/BATTLEDIM.md` / `docs/LEAKDB.md`).
## Development (uv, lint, CI)

`pyproject.toml` + `uv.lock` pin exact, reproducible versions. With [uv](https://docs.astral.sh/uv/) installed:

```bash
uv sync                      # create .venv with locked versions
uv run pytest -v             # tests, including an app smoke test
uv run ruff check .          # lint
uv run pre-commit install    # optional: lint + large-file check before each commit
```

If you change dependencies, edit both `pyproject.toml` and `requirements.txt`, then run `uv lock`. GitHub Actions (`.github/workflows/ci.yml`) runs lock check, lint, tests, train + evaluate and `pip-audit` on every pull request. Dependabot opens weekly dependency PRs.

## Using the app

`python -m streamlit run app.py`, then in the sidebar:

- **Dataset:** the 120-day simulated network (default), the original 14-day demo CSV, or your own upload (you pick the training cutoff).
- **Detector:** simple flow rule, flow + pressure rule (default), night flow, CUSUM or Isolation Forest.

Tabs:

- **At a glance:** headline numbers in plain words, which areas to visit first, a local investigation brief (visit order + why top warnings were reported), optional **Investigation brief with AI**, and the water-flow charts.
- **Ask AquaWatch:** a chat about the project and the warnings on screen, plus safe quick actions (see below).
- **Try a pretend leak:** add a synthetic leak to a copy of the held-out window and see whether it is flagged (no retrain).
- **Warnings:** incidents ranked by estimated extra water, each with a plain-language reason and a local crew brief. With a Grok API key, **Explain with AI** and **Draft crew note with AI** rewrite on demand (never auto-run; no leak prediction).
- **One area over time:** measured vs normal flow and pressure, with warnings and test leaks shaded.
- **How well it works:** local plain scorecard summary (always), optional **Explain this scorecard with AI** grounded on the scorecard facts, and every method scored on the same window.
- **How big should areas be?:** the DMA sizing study.

### Ask AquaWatch (chat)

The chat uses **Grok (xAI)** plus **local TF-IDF RAG** over allowlisted project docs, together with what the app is showing (period, method, top warnings). Answers must stay grounded in those docs and on-screen context; the assistant cannot edit files. The **Quick actions** are a fixed list of local checks (lint, type check, demo check, compare methods, tests, show settings); nothing else can run, and none of them change a file. Replies are scanned and anything that looks like a key is hidden.

`aquawatch evaluate` always prints a **Plain-language summary** of the scorecard. Pass `--explain` to optionally rewrite it with Grok + RAG when a key is present. The app also has button-only **Explain** / **crew note** / **priority** / **investigation brief** rewrites (Grok does not detect).

One-time setup:

1. Copy `.env.example` to `.env` and set `GROK_API_KEY` (from [console.x.ai](https://console.x.ai/)). Optional: `GROK_MODEL` (default `grok-4.7`).
2. Start the app: `python -m streamlit run app.py`

Optional Cursor fallback: set `AQUAWATCH_CHAT_BACKEND=cursor` and a Cursor API key. If no Grok key is set, the chat says so in plain words; the quick actions still work. Answers are AI-generated and can be wrong.

## Simulated dataset (WNTR)

`data/simulated/` holds a 120-day, 5-zone dataset with 40 leaks, produced by a hydraulic model (WNTR). Evaluate on it with:

```bash
aquawatch evaluate --dataset simulated
```

See [data/simulated/DATASHEET.md](data/simulated/DATASHEET.md) for how it was made, how to regenerate it, and its limits.

## Benchmarks: BattLeDIM, LeakDB, and Halifax DMA

BattLeDIM (L-Town) and LeakDB (Hanoi demo pack) let us exercise **AquaWatch’s own detectors** on public KIOS datasets. Neither path reimplements ASCE BattLeDIM competitor methods nor LeakDB’s MATLAB scorer — see [docs/BATTLEDIM.md](docs/BATTLEDIM.md) and [docs/LEAKDB.md](docs/LEAKDB.md).

Halifax DMA1 (4TU) is **real** hourly flow/pressure with **no leak labels** — use it for alarm-density checks only ([docs/HALIFAX.md](docs/HALIFAX.md)).

```bash
aquawatch battledim fetch && aquawatch battledim prepare
aquawatch evaluate --dataset battledim --profile rolling

aquawatch leakdb fetch && aquawatch leakdb prepare
aquawatch evaluate --dataset leakdb --profile rolling

aquawatch halifax fetch && aquawatch halifax prepare
aquawatch evaluate --dataset halifax --profile rolling
```

## Benchmark: BattLeDIM 2020 (detail)

To test on the standard public leak-detection benchmark (two years, 33 leaks, CC BY 4.0), run `scripts/fetch_battledim.py` then `scripts/prepare_battledim.py`. See [docs/BATTLEDIM.md](docs/BATTLEDIM.md) for how the data is mapped, how it is scored, and the results.

## DMA sizing study

How small must a metered zone be for AquaWatch to find leaks? Simulated zones of 10–200 m³/h with leaks of 2–10 m³/h give a rule of thumb: keep zones to about **5 × the smallest leak you need to catch within a day**. See [docs/DMA_SIZING.md](docs/DMA_SIZING.md), or the app's Insights tab.

## Cursor agent

To let the Cursor CLI agent work on the repo with the project's limits, put `CURSOR_API_KEY` in `.env` (copy `.env.example`) and run `scripts/cursor_agent.ps1` or `scripts/cursor_agent.sh`. See [docs/CURSOR_AGENT.md](docs/CURSOR_AGENT.md).

## Building it out

[docs/BUILD_GUIDE.md](docs/BUILD_GUIDE.md) lays out the path from this prototype to a pilot-ready system, step by step: package layout, a detector interface, walk-forward evaluation, supply cuts, storage, a scoring job, an incident workflow, an API, deployment and the pilot runbook.

## Running it as a service

`aquawatch ingest` / `replay` load data into a local SQLite store, `aquawatch score` (run hourly) raises and extends incidents, `aquawatch status` shows data freshness and open incidents, and `aquawatch incidents` advances the crew workflow (`ack` / `check` / `close`). See [docs/DATA_PLATFORM.md](docs/DATA_PLATFORM.md).

## Docs map

Start at [docs/INDEX.md](docs/INDEX.md). Short links:

| Topic | Doc |
|---|---|
| Detectors / limits | [docs/MODEL_CARD.md](docs/MODEL_CARD.md) |
| Datasets | [docs/DATASETS.md](docs/DATASETS.md) |
| Evaluation / golden | [docs/EVALUATION.md](docs/EVALUATION.md) |
| Thresholds | [docs/THRESHOLDS.md](docs/THRESHOLDS.md) |
| App tabs | [docs/APP_UI.md](docs/APP_UI.md) |
| Industry (pitch-safe) | [docs/INDUSTRY.md](docs/INDUSTRY.md) |
| Deep industry essay | [reports/AquaWatch industry readiness.md](reports/AquaWatch%20industry%20readiness.md) |

## REST API and Docker

`aquawatch serve` (after `pip install -e ".[api]"`) runs a small read-only API over the store: health and data freshness, zones and readings, incidents with their audit trail, and the crew workflow (`PATCH /incidents/{id}`). It has **no logins** (student submission), so it listens on this computer only. The dashboard's **Live warnings** tab reads from it (set `AQUAWATCH_API_URL` if it is not on `http://127.0.0.1:8000`): crews acknowledge a warning, send a crew and close it with an outcome, and every step is saved with an audit trail. `docker compose up -d --build` runs the API, an hourly scoring worker and the dashboard together. See [docs/API.md](docs/API.md). For a utility's own data (including zone positions and boundaries for the map), see [docs/REAL_DATA.md](docs/REAL_DATA.md) and the pilot plan in [docs/PILOT_RUNBOOK.md](docs/PILOT_RUNBOOK.md). To put the dashboard online, see [docs/DEPLOY.md](docs/DEPLOY.md) (Streamlit Community Cloud).

## Model card

[docs/MODEL_CARD.md](docs/MODEL_CARD.md) summarises what the detectors are for and not for, how they were trained (no labels) and tested, the key results, and the known failure modes.

## Learned forecast of normal (optional)

`--profile forecast` replaces the median "normal" with a label-free gradient-boosting forecast that also learns shared demand across zones. It never uses a zone's own recent flow, so a leak cannot become the new normal. In walk-forward tests the results were mixed (big gains for CUSUM and the vote in places, losses for Isolation Forest elsewhere), so it is not the default. See [docs/FORECAST.md](docs/FORECAST.md).

## How results are measured

`aquawatch evaluate` uses one chronological train/test split. `aquawatch evaluate --protocol walk-forward` repeats it over time: each detector's threshold is tuned on a validation window to an alarm budget (no labels), then it is scored on the next unseen test window, and results are pooled over the folds ([ADR 0002](docs/adr/0002-label-free-threshold-tuning.md)). Full metric definitions: [docs/EVALUATION.md](docs/EVALUATION.md).

Every detector is compared with the same code (`src/aquawatch/pipeline.py`): the simple flow rule, a flow + pressure rule, night flow (MNF), CUSUM and Isolation Forest. Training never uses the leak labels. Results are scored **per leak event** (events caught, real vs false alarm episodes, false alarms per zone-week, time to detect) with exact 95% confidence intervals and a random-alarm baseline. See [data/AquaWatch_Data_Notes.md](data/AquaWatch_Data_Notes.md) for the demo table and [data/simulated/DATASHEET.md](data/simulated/DATASHEET.md) for WNTR / intermittent numbers.

## Project structure

```text
AquaWatch/
  app.py                      # Streamlit UI (Jason / Romaro)
  configs/default.toml        # Detector thresholds, dataset cutoffs, app settings (typed, validated)
  pyproject.toml, uv.lock     # Package definition and locked dependencies
  src/aquawatch/              # The installable package
    cli.py                    # `aquawatch` command: evaluate, train, simulate, sizing, battledim, config
    config.py                 # File locations and fixed product wording
    settings.py               # Loads and validates configs/default.toml (+ AQUAWATCH__* overrides)
    schema.py, data_loader.py # Data contract (pandera) and loading
    model.py                  # Expected-flow profiles, label-free training filter, Isolation Forest
    baseline.py               # Flow rule, flow + pressure rule, night flow, CUSUM (score functions)
    detectors.py              # Detector interface (fit / score / alarms) + REGISTRY
    domain.py                 # LeakEvent, Alarm, Incident, RunInfo
    pipeline.py               # Builds features, runs every registered detector
    sensor_health.py          # Flags stuck/dead meters as data problems, never as leaks
    supply.py                 # Intermittent supply: masks cut and refill hours so refills are not "leaks"
    metrics.py, report.py     # Event-level scoring and the evaluation report
    alerts.py                 # Incident table for the app
    simulate.py, sizing.py    # WNTR simulator and DMA sizing study
    battledim.py, battledim_fetch.py  # BattLeDIM benchmark download + conversion
    leakdb.py, leakdb_fetch.py        # LeakDB Hanoi demo pack download + conversion
    halifax.py, halifax_fetch.py      # Halifax DMA1 (4TU) download + conversion
  scripts/                    # Thin wrappers around the `aquawatch` command (+ Cursor agent wrappers)
  tests/                      # pytest, incl. golden results (tests/golden/) and app smoke tests
  data/                       # Demo CSV, simulated data + datasheets (external/ is gitignored)
  docs/                       # INDEX map, architecture, datasets, eval, industry, ADRs (docs/adr/)
  models/                     # Generated model files (gitignored)
```

## Phase plan

1. **Stage 0 / Phase 1 (now):** CSV → detect → Streamlit demo → prove metrics  
2. **Stage 1:** Alert UX polish + inject demo (still synthetic)  
3. **Phase 2 (later only):** DB, login, hosting, field feedback — only if Stage 0/1 work

See [TEAM_WORK_SPLIT.md](TEAM_WORK_SPLIT.md) for the full person-by-person plan.

## Team

| Person | Role |
|---|---|
| Nathanael Coote | Team Lead |
| Nickel Small | Data & Model (primary) |
| Nicholas Smalling | Data & Model (support) |
| Jason Williams | Interface (primary) |
| Romaro Dixion | Interface (support) |
| Mahatma Williams | Tester & Presenter |
