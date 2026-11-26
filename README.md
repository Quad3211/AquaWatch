# AquaWatch Jamaica — Group 13

Phase 1 **test product** for the Smart Caribbean Utilities pitch: load zone flow/pressure readings, compare a simple rule to Isolation Forest, and show explainable investigation alerts.

**GitHub:** https://github.com/Quad3211/AquaWatch  
**Project board:** https://github.com/users/Quad3211/projects/1  
**Clone:** `git clone git@github.com:Quad3211/AquaWatch.git`

> Synthetic demonstration data only. Not endorsed by NWC, Miya Jamaica, or any named organisation. An alert means **investigate this pattern**, not **a leak is confirmed**.

## Stage 0 status (Team Lead)

- [x] Phase 1 scope locked — see [docs/STAGE0_SCOPE.md](docs/STAGE0_SCOPE.md)
- [x] Architecture documented — see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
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

| Method | Leaks caught (recall) | Real ÷ judged alarms (precision) | False alarms / zone-week |
|---|---|---|---|
| Flow + pressure rule | 19/21 | 137/154 | 0.4 |
| Isolation Forest | 18/21 | 128/167 | 0.9 |
| Vote (k of 4) | 20/21 | 22/44 | 0.5 |
| Random (same budget as AI) | 18/21 | 35/161 | 2.9 |

**Verdict on this simulated data:** the Isolation Forest did **not** beat the simple Flow + pressure rule (similar leaks caught, more false alarms). Long leaks make “caught” easy; precision is where the methods differ. The vote, which combines the AI with three rules, caught 20/21 with about 0.5 false alarms per zone-week. Re-run `aquawatch evaluate --dataset simulated` after any detection change and update this table if the numbers move.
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

- **Overview:** headline numbers and which zones to check first.
- **Try it:** inject a synthetic leak into a copy of the held-out window and compare before/after (no retrain).
- **Alerts:** incidents ranked by estimated extra water, each with a plain-language reason. Alarms less than 12 h apart in a zone are merged into one incident.
- **Chart:** measured vs expected flow and pressure, with detector incidents and injected leaks shaded; jump to an incident.
- **Metrics:** AI vs simple rule in plain words, every detector scored on the same window, and “How the AI works”.

## Simulated dataset (WNTR)

`data/simulated/` holds a 120-day, 5-zone dataset with 40 leaks, produced by a hydraulic model (WNTR). Evaluate on it with:

```bash
aquawatch evaluate --dataset simulated
```

See [data/simulated/DATASHEET.md](data/simulated/DATASHEET.md) for how it was made, how to regenerate it, and its limits.

## Benchmark: BattLeDIM 2020

To test on the standard public leak-detection benchmark (two years, 33 leaks, CC BY 4.0), run `scripts/fetch_battledim.py` then `scripts/prepare_battledim.py`. See [docs/BATTLEDIM.md](docs/BATTLEDIM.md) for how the data is mapped, how it is scored, and the results.

## DMA sizing study

How small must a metered zone be for AquaWatch to find leaks? Simulated zones of 10–200 m³/h with leaks of 2–10 m³/h give a rule of thumb: keep zones to about **5 × the smallest leak you need to catch within a day**. See [docs/DMA_SIZING.md](docs/DMA_SIZING.md), or the app's Insights tab.

## Cursor agent

To let the Cursor CLI agent work on the repo with the project's limits, put `CURSOR_API_KEY` in `.env` (copy `.env.example`) and run `scripts/cursor_agent.ps1` or `scripts/cursor_agent.sh`. See [docs/CURSOR_AGENT.md](docs/CURSOR_AGENT.md).

## Building it out

[docs/BUILD_GUIDE.md](docs/BUILD_GUIDE.md) lays out the path from this prototype to a pilot-ready system, step by step: package layout, a detector interface, walk-forward evaluation, supply cuts, storage, a scoring job, an incident workflow, an API, deployment and the pilot runbook.

## Running it as a service

`aquawatch ingest` / `replay` load data into a local SQLite store, `aquawatch score` (run hourly) raises and extends incidents, `aquawatch status` shows data freshness and open incidents, and `aquawatch incidents` advances the crew workflow (`ack` / `check` / `close`). See [docs/DATA_PLATFORM.md](docs/DATA_PLATFORM.md).

## Model card

[docs/MODEL_CARD.md](docs/MODEL_CARD.md) summarises what the detectors are for and not for, how they were trained (no labels) and tested, the key results, and the known failure modes.

## How results are measured

`aquawatch evaluate` uses one chronological train/test split. `aquawatch evaluate --protocol walk-forward` repeats it over time: each detector's threshold is tuned on a validation window to an alarm budget (no labels), then it is scored on the next unseen test window, and results are pooled over the folds ([ADR 0002](docs/adr/0002-label-free-threshold-tuning.md)).

Every detector is compared with the same code (`src/aquawatch/pipeline.py`): the simple flow rule, a flow + pressure rule, night flow (MNF), CUSUM and Isolation Forest. Training never uses the leak labels. Results are scored **per leak event** (events caught, real vs false alarm episodes, false alarms per zone-week, time to detect) with exact 95% confidence intervals and a random-alarm baseline. See [data/AquaWatch_Data_Notes.md](data/AquaWatch_Data_Notes.md) for the current table and [reports/AquaWatch industry readiness.md](reports/AquaWatch%20industry%20readiness.md) for the roadmap.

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
  scripts/                    # Thin wrappers around the `aquawatch` command (+ Cursor agent wrappers)
  tests/                      # pytest, incl. golden results (tests/golden/) and app smoke tests
  data/                       # Demo CSV, simulated data + datasheets (external/ is gitignored)
  docs/                       # Guides, benchmark and sizing write-ups, ADRs (docs/adr/)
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
