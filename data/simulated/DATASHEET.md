# Datasheet: AquaWatch WNTR-simulated dataset

**Files:** `aquawatch_wntr_readings.csv` (readings) and `aquawatch_wntr_events.csv` (one row per leak)
**Generator:** `src/aquawatch/simulate.py`, run by `scripts/simulate_network.py`
**Status:** synthetic research data. It is not NWC data, not calibrated to any real Jamaican network, and not endorsed by any organisation.

## Why it exists
The original 14-day demo CSV has only 3 leak events in its test window, too few to tell detectors apart (3/3 is consistent with a true catch rate as low as 29%). This dataset gives 40 leaks over 120 days, with sizes that run from easy to deliberately undetectable, produced by a hydraulic model instead of hand-drawn curves.

## How to regenerate
WNTR 1.5 has no Python 3.14 build yet, so run the generator with a separate Python through uv:

```bash
uv run --no-project --python 3.12 --with wntr==1.5.0 --with six python scripts/simulate_network.py
```

Options: `--days`, `--seed`, `--out`. The default is seed 13, 120 days from 2026-06-01. The same seed and WNTR version give identical files (checked by `tests/test_simulate.py`). The run takes about 30 seconds.

## What is simulated
| Part | Model |
|---|---|
| Network | One reservoir (head 95 m) feeding a 6 km trunk main. Five zones branch off it, each a 3×3 grid of junctions (250 m pipes, 150 mm) with one 250 mm inlet pipe. Zone elevations are 8–38 m plus local variation, so pressure differs by zone. |
| Hydraulics | WNTR `WNTRSimulator`, hourly steps, pressure-dependent demand (required pressure 20 m). |
| Demand | Residential daily profile with morning and evening peaks. On weekends the peak comes an hour later and use is 5% higher. Each node gets its own day-to-day (±5%) and hour-to-hour (lognormal σ = 0.08) variation. Zone mean inflows are 35–70 m³/h. |
| Leaks | 8 per zone, 40 in total, spread evenly through the run with no overlap within a zone. Each leak is a pressure-dependent orifice (WNTR `add_leak`, Cd = 0.75). 60% are **abrupt** (6–72 h, constant size). 40% are **incipient** (2–6 days): they start at a quarter of full size and grow in three steps over up to 4 days. The target size is 3–40% of the zone's mean inflow at 50 m pressure (log-uniform). |
| Measurements | The zone inlet flow meter (`flow_index`, **m³/h**) has ±1% noise. The far-end pressure logger (`pressure_index`, **m**) has ±0.15 m noise. |

## Columns
`aquawatch_wntr_readings.csv` uses the same columns as the demo CSV, so the whole pipeline runs on it unchanged. The column names stay as `*_index` for compatibility, but here they **are** in physical units (m³/h and m).

`aquawatch_wntr_events.csv` has:
- `event_id`, `zone`, `node`, `kind`
- `target_leak_m3h` and `target_fraction_of_inflow`: the leak size that was set
- `start`, `end`
- `peak_leak_m3h` and `leak_volume_m3`: what the simulator actually released, which differs from the target because real pressure differs from 50 m

A reading is labelled 1 while its zone has a leak releasing more than 0.0001 m³/h.

## Train / test split
The cutoff `2026-07-31` (`[datasets.simulated]` in `configs/default.toml`) gives 60 days for training and 60 days held out. 20 leaks start in each half. One leak runs across the cutoff, so 21 leaks are scored in the test window. Training does not use the labels.

## Results (`python scripts/AquaWatch_Evaluate.py --dataset simulated`)
21 leaks are scored in the test window. Expected flow uses the weekday/weekend × hour profile (`[profile] by = "day_type"` in `configs/default.toml`). Baseline thresholds are set once in `config.py` from standard practice; they were not tuned on the test window.

| Method | Leak events caught | Real / all alarms | False alarms per zone-week | Alarm density (episodes / zone-week) | Median hours to detect | Leaks < 5% of inflow caught |
|---|---|---|---|---|---|---|
| Simple flow rule (> 25%) | 10/21 (26–70%) | 36/36 | 0.0 | 0.8 | 22 | 0/8 |
| Flow + pressure rule | 19/21 (70–99%) | 137/154 | 0.4 | 3.6 | 5 | 7/8 |
| Night flow (MNF) | 21/21 (84–100%) | 48/50 | 0.0 | 1.2 | 14 | 8/8 |
| CUSUM on flow | 21/21 (84–100%) | 22/37 | 0.4 | 0.9 | 5 | 8/8 |
| Isolation Forest | 18/21 (64–97%) | 128/167 | 0.9 | 3.9 | 6 | 6/8 |
| Isolation Forest + persistence | 10/21 (26–70%) | 41/41 | 0.0 | 1.0 | 22 | 0/8 |
| Isolation Forest + neighbours | 13/21 (38–82%) | 77/101 | 0.6 | 2.4 | 22 | 4/8 |
| Vote (k of 4) | 21/21 (84–100%) | 24/46 | 0.5 | 1.1 | 4 | 8/8 |
| Random (same alarm budget as AI) | 18/21 (64–97%) | 35/161 | 2.9 | 3.8 | 8 | — |

Night flow uses a **lagged** night baseline (`[night_flow] baseline_lag_nights` in `configs/default.toml`): the median/MAD of nights in `[t − lag − lookback, t − lag)`, so a new leak cannot enter its own baseline. CUSUM can **hold** its statistic across supply-masked hours (`[cusum] hold_on_supply_mask`); design ARL0 under N(0,1) is printable via `aquawatch config --cusum-arl0` (not used to retune the test window).

What this shows:
- **Isolation Forest does not beat the standard baselines here.**
  - The flow-and-pressure rule sees the same two signals as Isolation Forest. It catches more leaks with fewer than half the false alarms.
  - CUSUM and lagged night flow catch every leak, including all 8 small ones; night flow still decides once per night so median time to detect is longer.
  - **Neighbours feature (experimental):** mean flow deviation of other zones at the same hour is label-free. On this split it catches 13/21 at 0.6 false alarms per zone-week — behind plain Isolation Forest (18/21) and the flow + pressure rule (19/21). It stays selectable; the app default is unchanged.
  - **Alarm density** (judged episodes per zone-week) sits beside false alarms per zone-week: a high catch rate with dense alarming is often just more alarms, not better precision.
- **The weekend fix mattered.** With the old hour-of-day profile (`--profile hour`), almost every false alarm fell on a weekend. Isolation Forest went from 5.6 to 0.9 false alarms per zone-week after the fix, and its median detection time fell from 28 to 6 hours.
- **CUSUM's alarms run on after a repair.** Its 37 alarm episodes are few, but 15 of them are false, because the build-up takes hours to fall back after a leak ends.
- **Event recall alone can be gamed.** Leaks last days, so random alarms also "catch" 18/21. Always read recall together with false alarms per zone-week and the real/all alarms column.
- **The simulator flatters simple methods.** Its demand has no holidays, events or seasonal drift, and every leak is a clean step or ramp. Real data will be harder for all methods. Treat this ranking as a hypothesis to test on NWC data, not a result.
- **Hour of week** (`--profile hour_of_week`) gives Isolation Forest similar recall but more false alarms (2.0 per zone-week), because 60 days leaves only about 8 readings per cell. It should help once there is a year of history.

## Walk-forward results (`aquawatch evaluate --dataset simulated --protocol walk-forward`)
There are 4 folds. Each trains on everything before its validation window, then has 14 days of validation and 14 days of test, moving forward 14 days per fold (first test window 2026-07-27, last ends 2026-09-21). That gives 25 test leaks in total. "Tuned" thresholds were chosen on each validation window **without labels**: the most sensitive threshold with at most 1 alarm per zone-week ([ADR 0002](../../docs/adr/0002-label-free-threshold-tuning.md)). "Default" means the fixed thresholds in `configs/default.toml`.

| Method | Thresholds | Leaks caught (95% CI) | Per-fold recall | Real / judged alarms | False alarms per zone-week | Median h to detect |
|---|---|---|---|---|---|---|
| **CUSUM on flow** | tuned | **24/25 (80–100%)** | 83–100% | 30/41 | 0.28 | 2 |
| CUSUM on flow | default | 25/25 (86–100%) | 100% | 26/51 | 0.62 | 2 |
| Flow + pressure rule | default | 22/25 (69–97%) | 83–100% | 134/151 | 0.42 | 1 |
| Isolation Forest | default | 22/25 (69–97%) | 75–100% | 124/156 | 0.80 | 2 |
| Night flow (MNF) | default | 21/25 (64–95%) | 78–100% | 36/36 | 0.00 | 2 |
| Night flow (MNF) | tuned | 14/25 (35–76%) | 25–83% | 21/21 | 0.00 | 2 |
| Simple flow rule | tuned | 13/25 (31–72%) | 44–67% | 19/19 | 0.00 | 1 |
| Isolation Forest | tuned | 11/25 (24–65%) | 25–50% | 40/44 | 0.10 | 13 |
| Flow + pressure rule | tuned | 9/25 (18–57%) | 0–67% | 21/21 | 0.00 | 3 |
| Random (same budget as tuned Isolation Forest) | — | 7/25 (12–49%) | 0–44% | 7/43 | 0.90 | 27 |

What this shows:
- **CUSUM is the strongest detector across time**, not only on one split. With thresholds tuned without labels to 1 alarm per zone-week, it catches 24 of 25 leaks with 0.28 false alarms per zone-week, a median of 2 hours after the leak starts.
- **The budget is strict here.** It counts every alarm, including those caused by real leaks in the validation window, and this simulation has a leak in each zone roughly every two weeks. So for most detectors the tuned thresholds come out stricter than the defaults: fewer false alarms, more missed leaks. The budget is a policy choice for the utility; try `--budget 2`.
- **Single splits can mislead.** Per-fold recall ranges widely (for example 25–50% for tuned Isolation Forest, 0–67% for the tuned flow + pressure rule), which is why the pooled counts with confidence intervals are the numbers to quote.
- Every detector beats random alarms with the same budget on both leaks caught and false alarms.

## Intermittent-supply scenario (`data/simulated/intermittent/`)
This is the same network and leak model, with **irregular supply lock-offs in zones 04 and 05**, as with NWC drought schedules. Regenerate it with:
`uv run --no-project --python 3.12 --with wntr==1.5.0 --with six --with-editable . aquawatch simulate --scenario intermittent` (seed 21).

- On about 40% of days, after the warm-up, supply to each of those zones is cut for a random 6–12 hours starting at a random hour. They are supplied 85–87% of the time.
- **During a cut** the inlet meter reads 0 and pressure falls to about 0.5 m. A `supply_on` column (1/0) records the schedule.
- **Refill surge:** the demand customers could not take is drawn back over the 3 hours after supply returns, front-loaded, modelling rooftop tanks. In the first hour back, inflow averages about 4.6 times normal (264 against 57 m³/h).
- Approximation: the cut is applied to demand and readings, not by closing the pipe in the hydraulic model, so a leak "running" during a cut is labelled but has no measurable flow.

**Supply handling** (`src/aquawatch/supply.py`, `[supply]` settings):
- Supply status comes from `supply_on` when present. Otherwise it is inferred: flow at most 5% of the zone's typical flow for 2–24 hours means a cut. Zero runs longer than 24 hours are left to sensor health as a dead meter. On this dataset the inference matches the true schedule exactly.
- Hours with supply off, and the first 4 hours after it returns, are **left out of the expected-flow profile and training, and never raise a leak alarm**. They are not reported as sensor faults.
- **Shared-network pressure:** a refill in zones 04–05 lowers pressure across the shared trunk main. Isolation Forest's label-free training filter used to drop those hours as unusual, so 96% of its false alarms in the *continuous* zones started while a neighbour was cut off or refilling. Hours with any network supply event are now always kept in training.

Results (`aquawatch evaluate --dataset intermittent`, last 60 days, 20 leaks), false alarms per zone-week:

| Method | Without supply handling | **With supply handling** | Leaks caught (with) |
|---|---|---|---|
| Simple flow rule | 0.9 | **0.0** | 15/20 |
| Flow + pressure rule | 1.1 | **0.2** | 19/20 |
| Night flow (MNF) | 0.2 | **0.0** | 13/20 |
| CUSUM on flow | 1.0 | **0.3** | 20/20 |
| Isolation Forest | 4.9 | **0.5** | 13/20 |
| Random (same budget as AI) | 5.2 | 1.1 | 10/20 |

By supply type (with handling):
- **Intermittent zones (8 leaks):** CUSUM catches 8/8, the flow + pressure rule 7/8, the simple rule 6/8, Isolation Forest 5/8, night flow 2/8.
- **Continuous zones (12 leaks):** CUSUM and the flow + pressure rule catch 12/12, night flow 11/12.
- **Night flow is the weak point in intermittent zones** (2/8): cuts at night blank out the window it relies on. A utility with night-time lock-offs should not rely on night flow in those zones.
- Leaks that start during a cut or a refill are only seen once supply is back to normal.

## Ablation: does each ingredient help? (`aquawatch ablation`)
Walk-forward results, with thresholds tuned to 1 alarm per zone-week (25 test leaks per dataset), given as leaks caught / false alarms per zone-week:

| Detector | Standard: tuned | Standard: default | Intermittent supply: tuned | Intermittent supply: default |
|---|---|---|---|---|
| Isolation Forest (flow only) | 0/25 / 0.00 † | 23/25 / 0.72 | 16/25 / 0.00 | 19/25 / 0.00 |
| + pressure (standard Isolation Forest) | 11/25 / 0.10 | 22/25 / 0.80 | 14/25 / 0.15 | 16/25 / 0.60 |
| + persistence (6 h and 24 h mean deviation) | 17/25 / 0.12 | 14/25 / 0.05 | 15/25 / 0.20 | 11/25 / 0.07 |
| CUSUM on flow (reference) | 24/25 / 0.28 | 25/25 / 0.62 | 18/25 / 0.42 | 24/25 / 0.47 |
| **Vote (2 of 4)** | 23/25 / 0.35 | 24/25 / 0.50 | **23/25 / 0.20** | 23/25 / 0.17 |
| Random (same budget) | 7/25 / 0.90 | — | 6/25 / 0.75 | — |

† No threshold met the budget on the validation windows, so tuning fell back to the strictest and raised no alarms. That is a limit of tuning to a fixed budget, not of the features.

What this shows:
- **Pressure does not help Isolation Forest here.** It is roughly neutral on the standard network and harmful under intermittent supply, where neighbours' refills move pressure on the shared main.
- **Persistence helps tuned Isolation Forest** (11 → 17 leaks on the standard network at similar false alarms), but it is still behind CUSUM, which accumulates evidence over time by design.
- **The vote is the most consistent detector:** 23/25 on both networks, with the lowest false alarms under intermittent supply.
- Following the guide's rule that only changes that beat the baseline become defaults, the standard Isolation Forest keeps its features. Persistence, neighbours and the vote are added as separate detectors.

## Known limits (not yet simulated)
- Theft or unexplained consumption (a sustained step may be leak *or* illegal use)
- Meter drift, random gaps and timestamp faults beyond the simple sensor-health flags
- Seasonal or holiday demand changes
- Explicit tank or pump operations (beyond inlet flow / far-end pressure)
- Real customer counts, and calibration against any NWC network

Intermittent lock-offs **are** simulated in `data/simulated/intermittent/` (`--dataset intermittent`); see the intermittent section above. Flat-lines and zero meters are handled in software (`sensor_health.py`), not as rich fault injections in the hydraulic run.

Every result on this dataset shows how a detector behaves on a plausible simulated network, not how it performs in the field.
