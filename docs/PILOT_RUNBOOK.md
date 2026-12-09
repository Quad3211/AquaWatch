# Shadow-mode pilot runbook (build guide E5)

How AquaWatch would be trialled with a water utility. **No pilot has taken place**, and no utility has agreed to one; this is the plan the project is ready to propose. AquaWatch is a research prototype, not endorsed by NWC or any utility.

## Principles

- **Shadow mode first:** AquaWatch runs alongside normal operations. Crews work exactly as before; nobody acts on its warnings until the utility decides to.
- **Read-only:** AquaWatch reads exported zone data (CSV or SFTP from a copy outside the control network). It never connects to, writes to or controls SCADA, pumps or valves.
- **Zone totals only:** no customer data.
- **Success is agreed in advance**, not chosen after seeing the results.

## Before starting

| Item | Owner | Notes |
|---|---|---|
| Data-sharing agreement, NDA, retention limits | Utility + project, with legal review | Zone-level data only |
| 3–10 metered zones (DMAs) chosen | Utility | Mix of continuous and scheduled supply; small zones work best ([DMA_SIZING.md](DMA_SIZING.md)) |
| Historical export: 2–12 months of hourly flow and pressure, plus the repair log | Utility | Format: [REAL_DATA.md](REAL_DATA.md) |
| Exit criteria (below) agreed in writing | Both | Fixed before any results are seen |
| **Authentication added to the API** | Project | Not built in this submission (build guide E4) |
| Deployment on a utility-approved machine | Both | `docker compose up` ([API.md](API.md)) |

## Stage 1: Offline back-test (2–4 weeks)

1. Validate and load the historical export (`aquawatch ingest`).
2. Fix the train/test cutoff and thresholds **before** scoring the test period.
3. Run every method (`aquawatch evaluate`), and compare warnings with the repair log.
4. Report per leak event, with confidence intervals and the random baseline, as in [EVALUATION.md](EVALUATION.md).

**Go on if** the chosen method clearly beats random alarms on the repair log, at an alarm rate crews can handle.

## Stage 2: Shadow mode (at least 8 weeks)

1. New exports arrive daily or hourly; `aquawatch score` runs on schedule (the `worker` service).
2. Warnings go to the **project team only**. Each week the team compares them with the utility's own leak reports and repairs.
3. Track: warnings per zone-week, how many matched a later repair, how many hours before the utility knew, and data problems (gaps, stuck meters).

## Stage 3: Live alerts to one utility contact (8–12 weeks)

1. One named utility contact receives the ranked warnings.
2. They decide whether to send a crew. Every warning is closed with an outcome (`leak_confirmed`, `no_leak_found`, `data_issue`, `planned_work`, `theft_suspected`) through the API or `aquawatch incidents`.
3. These outcomes are the first real measure of how well AquaWatch works.

## Example exit criteria (to be agreed with the utility)

| Measure | Example target |
|---|---|
| Share of field-checked warnings that found a leak or real problem | At least 1 in 3 |
| False alarms per zone-week | At most 0.5 |
| Lead time | Warnings at least a day before the leak would otherwise be reported |
| Data availability | At least 95% of hours received |

## How results will be reported

Per leak event, with 95% confidence intervals and the random baseline, separately for each stage. Claims stay within what the pilot measured: no water-savings figures unless the utility verifies them, and no statement that AquaWatch is endorsed unless the utility says so in writing.

## Stopping the pilot

Either side can stop at any time. On stopping, all utility data is deleted from AquaWatch's store and the agreed retention rules are followed.
