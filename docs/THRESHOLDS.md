# Thresholds and settings (fixed in advance)

**Source of truth:** [`configs/default.toml`](../configs/default.toml)  
**Loader:** `src/aquawatch/settings.py` (typed + validated; fingerprint on every evaluate/config)  
**Overrides:** `AQUAWATCH__SECTION__KEY=value` or `AQUAWATCH_CONFIG=/path/to.toml`  
**Inspect:** `aquawatch config` · design CUSUM ARL0 under N(0,1): `aquawatch config --cusum-arl0` (not test tuning)

These values are research parameters. **Do not change them to improve test-window scores.** Walk-forward may tune per fold on a **validation** window to an alarm budget ([ADR 0002](adr/0002-label-free-threshold-tuning.md)).

## Profile

| Key | Default | Meaning |
|---|---|---|
| `by` | `day_type` | Expected flow: zone × weekday/weekend × hour (`hour`, `hour_of_week`, `rolling` also allowed) |
| `rolling_days` | `28` | Window when `by = "rolling"` |

## Isolation Forest

| Key | Default | Meaning |
|---|---|---|
| `n_estimators` | `300` | Trees |
| `contamination` | `0.01` | Approx. fraction scored as anomalous |
| `random_state` | `17` | Reproducibility |
| `robust_z_cutoff` | `3.5` | Label-free: drop extreme training rows before fit |

## Rules

| Key | Default | Meaning |
|---|---|---|
| `flow_threshold` | `0.25` | Simple rule: flow > 25% above expected |
| `fp_flow_z` | `2.5` | Flow + pressure: flow this many robust SDs high |
| `fp_pressure_z` | `1.0` | …and pressure this many robust SDs low |

App default detector: **Flow + pressure rule** (`[app] default_detector`).

## Night flow (MNF)

| Key | Default | Meaning |
|---|---|---|
| `hours` | `[2, 3, 4]` | Night window (local) |
| `lookback_nights` | `14` | Baseline length |
| `baseline_lag_nights` | `7` | Lag so a new leak cannot enter its own baseline |
| `min_baseline_nights` | `5` | Else keep last good baseline |
| `k_mad` | `3.0` | Robust-SD multiplier |
| `min_rise` | `0.05` | Minimum fractional rise |

## CUSUM

| Key | Default | Meaning |
|---|---|---|
| `k` | `0.5` | Allowance (robust SDs / hour) |
| `h` | `8.0` | Alarm level |
| `hold_on_supply_mask` | `true` | Hold statistic across supply-masked hours |

## Sensor health / supply / voting / scoring

| Section | Defaults (summary) |
|---|---|
| `[sensor_health]` | `flatline_hours = 6` |
| `[supply]` | off if flow ≤ 5% of typical for 2–24 h; mask off + `refill_hours = 4` |
| `[voting]` | `k = 2` of 4 within `window_hours = 24` |
| `[scoring]` | hourly job: Vote, 56-day train (min 28), 7-day incident lookback |
| `[database]` | `path = "data/aquawatch.db"` |
| `[app]` | `incident_merge_hours = 12` |

## Walk-forward

| Key | Default |
|---|---|
| `train_days` / `val_days` / `test_days` / `step_days` | `42` / `14` / `14` / `14` |
| `alarm_budget_per_zone_week` | `1.0` |

## Dataset cutoffs

| Dataset | Cutoff | Notes |
|---|---|---|
| `demo` | `2026-11-11` | 10 / 4 day split |
| `simulated` | `2026-07-31` | 60 / 60 days |
| `intermittent` | `2026-07-31` | Same calendar as simulated |
| `battledim` | `2019-01-01` | + `detect_within_hours = 168` |
| `leakdb` | `2017-07-01` | Midpoint placeholder; prepare prints exact mid |
| `halifax` | `2016-01-01` | Train 2015 / hold out 2016; no leak labels |

See [DATASETS.md](DATASETS.md).
