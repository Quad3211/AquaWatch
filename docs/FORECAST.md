# Learned forecast of "normal" (`--profile forecast`)

Every AquaWatch detector compares a reading with what is **normal** for that zone at that time. By default, normal is the median flow and pressure for the zone, weekday or weekend, and hour (`profile.by = "day_type"`). The **forecast profile** learns normal with a machine-learning model instead, so that every detector can benefit from a sharper "what should the flow be right now?".

It is **optional**. The default profile is unchanged, because the results below do not show a consistent improvement, and switching the default on test results would break the rule against tuning on the test window.

```bash
aquawatch evaluate --dataset simulated --profile forecast
aquawatch evaluate --dataset simulated --protocol walk-forward --profile forecast
aquawatch evaluate --dataset intermittent --protocol walk-forward --profile forecast
```

## How it works (`src/aquawatch/forecast.py`)

- **Model:** scikit-learn `HistGradientBoostingRegressor` (already a dependency). Two models: one predicts flow as a ratio to the median profile, one predicts pressure as an offset from it.
- **Inputs:** zone, hour, day of week; the median, over the **other** zones at the same hour, of how far their flow and pressure are from their own medians (a shared-demand signal such as hot days or holidays); and day of year, but only when the training window covers at least 330 days, because trees cannot extrapolate a season they never saw.
- **Not an input: the zone's own recent flow.** A model that sees last week's flow learns a lasting leak as the new normal and hides it. Because of this, a leak in one zone cannot change that zone's own forecast (tested).
- **No labels.** Training uses the training window minus supply-masked hours and minus rows that already look unusual (the same robust filter Isolation Forest uses). The leak labels are never read (tested).
- **Honest training errors.** Deviations for the training window come from out-of-fold predictions over 4 contiguous time blocks, so detectors are calibrated on real forecast errors rather than the model's fit to its own training data.
- **Fixed settings.** `FORECAST_PARAMS` in `forecast.py` (200 trees, learning rate 0.05, 15 leaves, at least 50 rows per leaf, L2 1.0, seed 0) were set in advance, not tuned on any test window.
- **One meter.** With a single zone (BattLeDIM) there are no other zones, so the shared-demand inputs are left out.

## Results (December 2026, simulated data only)

Leaks caught and false alarms per zone-week. "Tuned" means thresholds tuned on a separate validation window to at most 1 alarm per zone-week, without labels.

**Walk-forward, simulated network (4 folds, 25 test leaks)**

| Method | Median profile | Forecast profile |
|---|---|---|
| Vote (k of 4), tuned | 23/25 at 0.38 | 23/25 at **0.15** |
| CUSUM, default thresholds | 25/25 at 0.62 | 25/25 at **0.30** |
| CUSUM, tuned | 24/25 at 0.28 | 23/25 at 0.40 |
| Isolation Forest, tuned | 11/25 at 0.10 | 12/25 at 0.07 |
| Isolation Forest + neighbours, tuned | 8/25 at 0.12 | 13/25 at 0.12 |
| Isolation Forest + persistence, tuned | 17/25 at 0.12 | 14/25 at 0.15 |
| Flow + pressure rule, default | 22/25 at 0.42 | 20/25 at 0.38 |
| Random alarms (same budget) | 7/25 at 0.90 | 4/25 at 0.78 |

**Walk-forward, intermittent supply (4 folds, 25 test leaks)**

| Method | Median profile | Forecast profile |
|---|---|---|
| CUSUM, tuned | 18/25 at 0.42 | **23/25** at 0.45 |
| Isolation Forest + neighbours, tuned | 15/25 at 0.12 | 16/25 at 0.03 |
| Vote (k of 4), tuned | 23/25 at 0.20 | 23/25 at 0.23 |
| Flow + pressure rule, default | 23/25 at 0.10 | 23/25 at 0.07 |
| Isolation Forest, tuned | 14/25 at 0.15 | 11/25 at 0.15 |

**Single split.** Simulated network (21 test leaks): Isolation Forest 18/21 at 0.9 → 18/21 at 0.7; flow + pressure rule 19/21 at 0.4 → 18/21 at 0.3, with median time to detect 5 h → 9 h. Intermittent supply (20 test leaks): Isolation Forest 13/20 → 14/20 at 0.5; flow + pressure rule 0.2 → 0.1 false alarms; vote 0.1 → 0.3 false alarms.

**BattLeDIM 2020.** Runs, but is not informative: random alarms at the same budget also catch 19/19 leaks, because some leak is active almost all year (see [BATTLEDIM.md](BATTLEDIM.md)).

## What the results mean

- **Some gains are large:** CUSUM caught 5 more leaks under intermittent supply, and the vote had 60% fewer false alarms on the simulated network.
- **They are not consistent:** Isolation Forest got worse under intermittent supply, and Isolation Forest + persistence got worse on the simulated network. With 25 test leaks, differences of 1–3 leaks are within the noise (see the confidence intervals in the full output).
- **This is expected on this data.** The simulator gives each node independent day-to-day demand noise, with no shared weather, holidays or seasons. That shared variation is exactly what the forecast is built to learn, so the median profile is already close to the true normal here. The forecast's main value would show on real utility data, which this project does not have.
- **Default unchanged.** `profile.by` stays `"day_type"`. Any change should be decided on a validation window or real pilot data, never on these test numbers.

## Next steps

- Test on real zone data with shared demand and seasons (a utility pilot, or a labelled real-demand benchmark).
- If it holds up, try pairing the forecast with CUSUM and the vote specifically, since they gained the most.
