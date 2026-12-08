# Streamlit app UI

Entry: `python -m streamlit run app.py` (or `aquawatch demo check` on the presentation laptop).  
Implementation: `app.py` + helpers in `src/aquawatch/` (`alerts`, `whatif`, `plain_report`, `assistant`, `demo`).

Every screen shows a **simulated-data** banner. An alert means **investigate this pattern**, not **leak confirmed**.

## Sidebar

| Control | Role |
|---|---|
| **Dataset** | `simulated` (default), `intermittent`, `demo`, or upload CSV (pick cutoff) |
| **Detector** | One method drives overview / warnings / charts; all methods appear under **How well it works** |
| Training / model note | Uses saved `models/` scores when sidecar matches; otherwise trains live and says so |

Default detector: **Flow + pressure rule** (`configs/default.toml` `[app]`).

## Tabs

### At a glance

- Plain headline (period, method, warning count, estimated extra water).
- **Which areas need a visit?**: switch between a **Map** (areas on a real background map, circle size = extra water, red / amber / green with words, optional shaded boundaries) and a **Network diagram** (reservoir, main pipe, one circle per area). Built-in data uses made-up positions near Kingston, labelled as such; load your own under *Map positions* in the sidebar ([REAL_DATA.md](REAL_DATA.md)). Next to it, a ranked bar chart of extra water by area.
- **When and where**: a heatmap, one row per area and one square per day, brighter = further above normal, red dots on days with a warning.
- **Investigation brief** (local visit order + why top warnings were reported).
- Optional **Investigation brief with AI** (Grok rewrite; button only; needs `GROK_API_KEY`).
- Water-flow charts for the window.

### Ask AquaWatch

- Chat grounded on **RAG allowlist** docs + on-screen context (`assistant.py`, `rag.py`).
- Cannot edit files or invent metrics outside retrieved/on-screen facts.
- Fixed **Quick actions** only (lint, mypy, demo check, evaluate, tests, show settings).
- Default backend: Grok (`GROK_API_KEY`); optional `AQUAWATCH_CHAT_BACKEND=cursor`.

### Try a pretend leak

- Inject a synthetic leak into a **copy** of the held-out window (`whatif.py`).
- Re-scores live; reports flagged / not flagged and hours to first alarm.
- Does not retrain the Isolation Forest.

### Warnings

- **When each warning happened**: a timeline, one row per area (blue = matched a test leak, grey = false warning).
- Incidents ranked by estimated extra water.
- Plain reason + local **crew brief** per warning.
- Optional **Explain with AI** / **Draft crew note with AI** (button only).

### Live warnings

- Two charts: every warning by workflow step, and open warnings by area.
- The live view: reads only from the AquaWatch API (`aquawatch serve`), never computes anything itself.
- Data freshness, open warnings, and a status filter.
- Per warning: reason, audit trail, and one button for the next step (Acknowledge → Send a crew to check → Close with an outcome).
- If the API is not running, it says how to start it; the other tabs work without it. See [API.md](API.md).

### One area over time

- Measured vs expected flow and pressure for one zone.
- Warning windows and injected test leaks shaded.

### How well it works

- Local plain scorecard summary (always offline).
- Optional **Explain this scorecard with AI**.
- Side-by-side method table for the loaded window (same event-level metrics as CLI).

### How big should areas be?

- DMA sizing study UI ([DMA_SIZING.md](DMA_SIZING.md)).

## Demo prep

```bash
aquawatch train          # models + demo scores
aquawatch demo prepare   # scored CSVs under models/
aquawatch demo check     # AppTest safety check
```

Spoken path: [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

## What the UI must never do

- Connect to or control pumps, valves, or SCADA.
- Auto-run Grok on every page load (Explain is always explicit).
- Present AI chat output as a detection decision.
- Hide the simulated-data / investigate wording.
