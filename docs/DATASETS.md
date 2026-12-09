# AquaWatch datasets

All built-in datasets are **synthetic or public benchmarks**. None are NWC telemetry. Labels exist only to score detectors after the fact.

For a map of every doc, see [INDEX.md](INDEX.md).

## Quick catalog

| Name | CLI `--dataset` | Where it lives | Train / test cutoff | Best detailed write-up |
|---|---|---|---|---|
| 14-day demo CSV | `demo` | `data/AquaWatch_Synthetic_Sensor_Data.csv` | `2026-11-11` | [`data/AquaWatch_Data_Notes.md`](../data/AquaWatch_Data_Notes.md) |
| 120-day WNTR continuous | `simulated` | `data/simulated/` | `2026-07-31` | [`data/simulated/DATASHEET.md`](../data/simulated/DATASHEET.md) |
| WNTR + lock-offs (Z04–05) | `intermittent` | `data/simulated/intermittent/` | `2026-07-31` | Same DATASHEET § Intermittent; summary below |
| BattLeDIM L-Town | `battledim` | `data/external/` (gitignored) after fetch | `2019-01-01` | [BATTLEDIM.md](BATTLEDIM.md) |
| LeakDB Hanoi demo | `leakdb` | `data/external/` after fetch | midpoint (~`2017-07-01`) | [LEAKDB.md](LEAKDB.md) |
| Halifax DMA1 (4TU) | `halifax` | `data/external/` after fetch | `2016-01-01` | [HALIFAX.md](HALIFAX.md) |

Cutoffs live under `[datasets.*]` in `configs/default.toml` ([THRESHOLDS.md](THRESHOLDS.md)).

## Shared schema

Hourly rows validated by `src/aquawatch/schema.py`:

| Column | Role |
|---|---|
| `timestamp`, `zone` | Identity |
| `flow_index`, `pressure_index` | Inflow and pressure (demo: relative indices; WNTR: m³/h and m) |
| `hour` | Hour of day |
| `simulated_leak_label`, `simulated_event_id` | Evaluation only — **never training** |
| `supply_on` (optional) | 1/0 supply schedule (intermittent / inferred elsewhere) |

## Demo CSV (`demo`)

- 1,680 hours, 5 fictional zones, 1–14 Nov 2026, six injected scenarios.
- Only **3** held-out leak events — too few to separate methods from chance.
- Prefer the WNTR sets for method comparison.

## Continuous WNTR (`simulated`)

- 120 days, 5 zones, 40 orifice leaks (abrupt + incipient), seed 13.
- 60/60-day split → **21** scored test leaks (one straddles the cutoff).
- Regenerate: `uv run --no-project --python 3.12 --with wntr==1.5.0 --with six --with-editable . aquawatch simulate`
- Full hydraulics, columns, and result tables: `data/simulated/DATASHEET.md`.

## Intermittent WNTR (`intermittent`)

Same network and leak model as `simulated`, with **irregular supply lock-offs in zones 04 and 05** (Jamaica-like drought schedules). Seed **21**.

Regenerate:

```bash
uv run --no-project --python 3.12 --with wntr==1.5.0 --with six --with-editable . aquawatch simulate --scenario intermittent
```

Behaviour (detail in the DATASHEET):

- ~40% of days after warm-up: 6–12 h cuts; zones supplied ~85–87% of the time.
- Cut hours: inlet flow 0, pressure ~0.5 m; `supply_on` records the schedule.
- Refill surges (rooftop tanks) can push first-hour inflow ~4–5× normal — look like bursts if unmasked.
- `src/aquawatch/supply.py` masks off + first 4 refill hours from baseline, training, and leak alarms.
- Shared-main pressure: neighbour refills move other zones; IF training keeps network-event hours so continuous zones are not “taught” those as outliers.

Headline held-out (20 test leaks, with supply handling): CUSUM 20/20 at 0.3 false alarms/zone-week; night flow weak in lock-off zones (2/8). Vote is strongest under walk-forward + intermittent. Quote numbers from `data/simulated/DATASHEET.md`, not from memory.

## Public benchmarks

- **BattLeDIM:** whole-town meter; AquaWatch detectors only — **not** the official ASCE leaderboard. Small leaks in a large zone → no detector reliably beats random.
- **LeakDB Hanoi demo:** network-aggregate demands + median pressure; not the MATLAB LeakDB scorer.
- **Halifax DMA1 (4TU):** real hourly flow/pressure for one DMA (2015–2016). **No leak labels** — evaluate reports alarm density only; not NWC data.

Fetch/prepare need an explicit user OK for downloads (`aquawatch battledim fetch` / `aquawatch leakdb fetch` / `aquawatch halifax fetch`).

## Upload / custom CSV

The Streamlit sidebar can load a user CSV with the same columns. The user picks the training cutoff. Same honesty banner applies.

## Which dataset to quote

| Goal | Use |
|---|---|
| Method ranking / README table | `simulated` |
| Jamaica lock-off realism | `intermittent` |
| Short pitch CSV story | `demo` (with “only 3 events” caveat) |
| External comparability | `battledim` / `leakdb` after prepare |
| Unlabelled real DMA alarm density | `halifax` after prepare ([HALIFAX.md](HALIFAX.md)) |
| Zone size rule of thumb | sizing study ([DMA_SIZING.md](DMA_SIZING.md)), not a CSV dataset |
