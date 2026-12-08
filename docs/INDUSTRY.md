# Industry context (pitch-safe summary)

Curated for docs and Ask AquaWatch. **Deep essay:** [`reports/AquaWatch industry readiness.md`](../reports/AquaWatch%20industry%20readiness.md). **Source register:** [AquaWatch_Research_and_Sources.md](AquaWatch_Research_and_Sources.md). Research memos under `research_notes/` are optional depth and are **not** edited by agents or indexed by chat RAG.

AquaWatch is a university research prototype on **simulated / public benchmark data**. It is not endorsed by NWC, Miya, or any utility.

## The problem (Jamaica)

- NWC non-revenue water is reported very high: OUR FY2024/25 ~**74%** of production; later public statements ~**70%**. Present dated figures separately — they are not the same measurement.
- NRW includes leaks, unauthorised use, meter error, and authorised unbilled use — **not** “percent of water physically leaking” alone.
- Government Water Compact targets lower NRW over time; Miya co-managed zones show DMA / pressure-management programmes can cut losses.
- Realistic users: NRW / network ops teams and future performance-based contractors — not a replacement for acoustic surveys or NWC/Miya field work.

## What works in practice

Industry practice centres on **DMAs**, pressure management, **minimum night flow (MNF)**, residual / CUSUM-style monitors, and managed **incidents** (type, zone, volume, workflow) — not raw hourly anomaly flags. Commercial systems (e.g. TaKaDu, Info360-class tools) emphasise events and crew loops; vendor catch rates are usually not independently published.

AquaWatch’s role, if piloted, would be a **read-only prioritisation layer**: flag zones whose inflow/pressure look unusual so crews know where to check first.

## Jamaican design constraints (why our code looks like this)

| Reality | Prototype response |
|---|---|
| Intermittent supply / lock-offs | `intermittent` dataset + `supply.py` masks cuts and refill surges |
| Refills look like bursts | Mask first refill hours; never train/alarm on them as leaks |
| Sparse zone meters | Zone-hour aggregates only; no customer-level data |
| Label scarcity | Label-free training; leak IDs for scoring only |
| Crew time is scarce | Report false alarms per zone-week; alarm budgets in walk-forward |
| Shared mains | Neighbour refill can move pressure — documented IF failure mode |

## What AquaWatch measured (simulated)

See [MODEL_CARD.md](MODEL_CARD.md) and [EVALUATION.md](EVALUATION.md). Short version:

- On the 120-day continuous sim, **CUSUM / lagged night flow / vote** are strong; Isolation Forest did **not** beat the flow + pressure rule on false-alarm burden.
- Under intermittent supply, **vote** is most consistent; **night flow is weak** in lock-off zones.
- On BattLeDIM-scale zones, small leaks are hard — **no detector reliably beats random**.

## Pitch-safe claims

**Can say**

1. AquaWatch flags unusual zone flow/pressure patterns for **investigation**.
2. On **named simulated / benchmark** runs, method A caught *k/n* leaks at *x* false alarms per zone-week (with CI / random baseline).
3. It is designed to sit beside logger exports and field checks, not replace them.
4. Supply masking and label-free training exist because real utilities lack leak labels and have lock-offs.

**Must not say**

1. Confirms a leak / pinpoints the pipe.
2. Saves a specific volume of real NWC water.
3. Outperforms NWC or Miya in the field.
4. “First leak detection in Jamaica” or endorsement by any named organisation.
5. That BattLeDIM/LeakDB runs are official competition leaderboard scores.

## Harm of wrong alerts

| Error | Harm | Mitigation in the product |
|---|---|---|
| False alarm | Wasted crew time; operators ignore the tool | Density + false alarms/zone-week; human verify; budgeted walk-forward |
| Missed leak | Loss continues | Report recall with CI; never claim 100% catch; keep zones small enough ([DMA_SIZING.md](DMA_SIZING.md)) |
| Overclaim on synthetic data | Loss of trust | Banner, datasheets, this claims list |

## Roadmap pointer

The industry-readiness report orders gaps (MNF, persistence, label-free training, event metrics, CI, storage). Many are already implemented in code; remaining pilot work is in [BUILD_GUIDE.md](BUILD_GUIDE.md) Phases D–E (API, deploy, runbook) and a **shadow-mode** agreement — still read-only.
