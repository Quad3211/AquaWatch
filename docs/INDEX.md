# AquaWatch docs map

Start here when you need to answer a question about the project. Prefer these files over inventing numbers. **Simulated data only** — an alert means *investigate*, not *leak confirmed*.

## By question type

| If you need… | Read |
|---|---|
| What the product does / AI features | [AI_IN_AQUAWATCH.md](AI_IN_AQUAWATCH.md) |
| Detectors, training, failure modes, headline results | [MODEL_CARD.md](MODEL_CARD.md) |
| How the code is layered today | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Which datasets exist and where numbers live | [DATASETS.md](DATASETS.md) |
| How we score methods (metrics, protocols, golden) | [EVALUATION.md](EVALUATION.md) |
| Fixed thresholds and cutoffs | [THRESHOLDS.md](THRESHOLDS.md) |
| Learned forecast of normal (`--profile forecast`) and its results | [FORECAST.md](FORECAST.md) |
| Streamlit tabs and demo path | [APP_UI.md](APP_UI.md), [DEMO_SCRIPT.md](DEMO_SCRIPT.md) |
| Jamaica / industry framing (pitch-safe) | [INDUSTRY.md](INDUSTRY.md), [AquaWatch_Research_and_Sources.md](AquaWatch_Research_and_Sources.md) |
| BattLeDIM / LeakDB / Halifax DMA | [BATTLEDIM.md](BATTLEDIM.md), [LEAKDB.md](LEAKDB.md), [HALIFAX.md](HALIFAX.md) |
| Zone size study | [DMA_SIZING.md](DMA_SIZING.md) |
| SQLite ingest / score / incidents | [DATA_PLATFORM.md](DATA_PLATFORM.md) |
| REST API, Docker stack | [API.md](API.md) |
| Using a utility's own data (export format) | [REAL_DATA.md](REAL_DATA.md) |
| How a shadow-mode pilot would run | [PILOT_RUNBOOK.md](PILOT_RUNBOOK.md) |
| How to put the dashboard online (Streamlit Community Cloud; why not Vercel) | [DEPLOY.md](DEPLOY.md) |
| Path to pilot (Phases A–E) | [BUILD_GUIDE.md](BUILD_GUIDE.md) |
| Course gaps / process | [GUIDE_GAP_CHECKLIST.md](GUIDE_GAP_CHECKLIST.md), [STAGE0_SCOPE.md](STAGE0_SCOPE.md) |
| Design decisions | [adr/](adr/) |

## Authoritative companions (not under `docs/`)

| Topic | Path |
|---|---|
| Install, results table, commands | [`README.md`](../README.md) |
| Agent / honesty rules | [`AGENTS.md`](../AGENTS.md) |
| 14-day demo CSV + demo eval table | [`data/AquaWatch_Data_Notes.md`](../data/AquaWatch_Data_Notes.md) |
| 120-day WNTR + intermittent numbers | [`data/simulated/DATASHEET.md`](../data/simulated/DATASHEET.md) |
| Industry roadmap essay (deep) | [`reports/AquaWatch industry readiness.md`](../reports/AquaWatch%20industry%20readiness.md) |
| Research memos (deep; not in chat RAG) | [`research_notes/`](../research_notes/) |
| Threshold literals | [`configs/default.toml`](../configs/default.toml) |

## Ask AquaWatch (chat RAG)

The in-app chat retrieves from an **allowlist** in `src/aquawatch/rag.py` (this index, model card, AI write-up, datasets, evaluation, thresholds, app UI, industry summary, benchmarks, platform, DMA sizing, README, and the two data markdown files). It deliberately skips `research_notes/`, `reports/`, pitch decks, and secrets. For full industry depth, open the report linked above.

## Keeping docs honest

After detection or evaluation changes: re-run `aquawatch evaluate --dataset simulated` (and intermittent / walk-forward if relevant), update `data/simulated/DATASHEET.md` and `data/AquaWatch_Data_Notes.md`, then align [MODEL_CARD.md](MODEL_CARD.md) / [EVALUATION.md](EVALUATION.md). Golden snapshot: `tests/golden/event_results.json`.
