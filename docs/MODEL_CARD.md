# Model card: AquaWatch leak-alert detectors

This card follows the "model card" idea (Mitchell et al., 2019): what the detectors are for, how they were trained and tested, and where they fail. It covers every detector in `src/aquawatch/detectors.py`. **Everything below was measured on simulated data.**

## Overview
| | |
|---|---|
| What it does | Flags hours when a metered zone's (DMA's) inflow and pressure look unusual compared with the zone's own history, so a person can **investigate**. |
| Output | Alarm episodes merged into incidents, each with start time, duration, extra flow above expected, estimated extra water and a plain-language reason. |
| Detectors | Simple flow rule, flow + pressure rule, night flow (MNF), CUSUM on flow, Isolation Forest, Isolation Forest + persistence, Isolation Forest + neighbours (experimental shared-network feature), and a vote (at least 2 of 4 core detectors agreeing). |
| Owner | AquaWatch Jamaica group project (research prototype). Not endorsed by NWC or any utility. |
| Versioning | Every run prints a settings fingerprint and the git version (`aquawatch config`, `aquawatch evaluate`). The saved model stores both in `models/model_metadata.json`. |

## Intended use
- **For:** research and demonstration; planning a shadow-mode pilot; deciding how large DMAs should be (see [DMA_SIZING.md](DMA_SIZING.md)).
- **Users:** analysts and water-loss engineers who check every alert against other evidence before any field action.
- **Out of scope:**
  - confirming that a leak exists
  - locating a leak inside a zone
  - estimating water savings
  - any automatic control of pumps, valves or supply
  - any use on customer-level data

AquaWatch is read-only analytics.

## Inputs
Hourly inflow (`flow_index`) and pressure (`pressure_index`) per zone, validated by `src/aquawatch/schema.py`. An optional `supply_on` column gives the supply schedule; without it, supply cuts are inferred. No personal data is used.

## Training (no labels)
- **Expected flow** is the median flow for each zone, day type and hour of day over the training window. A rolling 28-day version is available.
- **Detectors are fitted without leak labels.** Isolation Forest drops unusual rows with a robust z-score filter instead of using labels. A test checks this for every registered detector.
- **Readings left out of training:**
  - suspected sensor faults (flat-lined, zero, or no baseline)
  - supply cuts and the 4 hours after supply returns
- Hours with any supply event elsewhere on the network are deliberately *kept* in Isolation Forest's training (see "Known failure modes").
- **Thresholds** are fixed in `configs/default.toml`. In walk-forward evaluation they are tuned per fold to an alarm budget, again without labels ([ADR 0002](adr/0002-label-free-threshold-tuning.md)).

## Evaluation
Results are reported **per leak event**, never per hour on their own:
- leaks caught, with an exact 95% confidence interval
- real against judged alarms
- false alarms per zone-week
- median hours to detect

Each is compared with **random alarms at the same alarm budget**.

| Test | Data | Key result |
|---|---|---|
| Single split | 120-day, 5-zone WNTR simulation, 21 test leaks | Flow + pressure rule 19/21 at 0.4 false alarms per zone-week (density 3.6). Lagged night flow 21/21 at 0.0 (density 1.2). CUSUM 21/21 at 0.4. Isolation Forest 18/21 at 0.9 (density 3.9). Vote 21/21 at 0.5. Random 18/21 at 2.9. |
| Walk-forward, 4 folds, tuned to 1 alarm per zone-week | Same simulation, 25 test leaks | **CUSUM 24/25 at 0.28.** Vote 23/25 at 0.35. Isolation Forest + persistence 17/25 at 0.12. Isolation Forest 11/25 at 0.10. Random 7/25 at 0.90. |
| Intermittent supply, single split | Zones 04–05 on irregular lock-offs, 20 test leaks | With supply handling, false alarms per zone-week: rule 0.0, flow + pressure 0.2, night flow 0.0, CUSUM 0.3, Isolation Forest 0.5 (4.9 without handling). CUSUM catches 20/20; night flow 13/20 (weak in lock-off zones). |
| Intermittent supply, walk-forward | Same, 25 test leaks | **Vote 23/25 at 0.20.** CUSUM 18/25 at 0.42 when tuned, 24/25 at 0.47 with defaults. |
| Zone size | Zones of 10–200 m³/h with 2–10 m³/h leaks | Leaks of 20% or more of zone inflow are caught within a day almost always; under 10% they are mostly missed. |
| BattLeDIM 2020 | One meter for a whole town, 2019 test year | **No detector reliably beats random alarms.** The zone is too large for its 2–7% leaks. Not the official ASCE leaderboard. |
| LeakDB (Hanoi demo) | Network-aggregate demands + median pressure | Optional second public benchmark; AquaWatch detectors only — not the LeakDB MATLAB scorer. |

Optional **learned forecast of normal** (`--profile forecast`, gradient boosting, label-free): mixed in walk-forward tests: CUSUM 18/25 → 23/25 under intermittent supply and the vote's false alarms 0.38 → 0.15 on the simulated network, but Isolation Forest 14/25 → 11/25 under intermittent supply. Not the default. See [FORECAST.md](FORECAST.md).

## Recommendations from the evidence
- **CUSUM** for small DMAs with continuous supply. The **vote** where supply is intermittent, or where crews can only handle a few alarms.
- **Keep DMAs small:** about 5 × the smallest leak you need caught within a day.
- **Do not rely on night flow** in zones with night-time lock-offs.
- **Pressure does not help Isolation Forest** in these simulations, and hurts it when neighbours' refills move pressure on a shared main. Flow-only Isolation Forest did as well or better, per `aquawatch ablation`.

## Known failure modes
- **Small leaks in large zones** are indistinguishable from normal variation (sizing study, BattLeDIM).
- **Supply cuts and refills.** Without the supply module, refill surges look like bursts. With it, a leak that starts during a cut or refill is only seen once supply is normal again.
- **Shared mains.** Refills in one zone shift pressure in others. Without network-event-aware training, Isolation Forest produced 96% of its false alarms in continuous zones during neighbours' supply events.
- **Dead or stuck meters.** Zero or baseline-less readings raise no alarm but are reported. Non-zero flat-lines still alarm, so a stuck meter can cause false alarms until fixed.
- **Seasonal drift.** A static profile learned once drifts. Use the rolling profile for long deployments.
- **The simulation is cleaner than reality:** no holidays, no theft, no meter drift, and simple leak shapes. Every number here is an upper bound until tested on NWC data.

## Ethical and safety notes
- Alerts must be framed as "investigate this pattern", never "leak confirmed". The app shows a simulated-data banner.
- Crew time is a cost. The alarm budget and false alarms per zone-week are reported for that reason.
- There is no customer-level data, and the design is read-only, so there is no path to control operational systems.

## Updating this card
Re-run these after any change to detection, thresholds or data, and update the numbers above together with `data/simulated/DATASHEET.md`:
- `aquawatch evaluate --dataset simulated`
- `aquawatch evaluate --dataset simulated --protocol walk-forward`
- `aquawatch evaluate --dataset intermittent`
- `aquawatch ablation`

The golden test (`tests/test_golden_results.py`) flags any change to the results.
