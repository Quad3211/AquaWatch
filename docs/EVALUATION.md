# How AquaWatch evaluates detectors

Implementation: `src/aquawatch/metrics.py`, `src/aquawatch/report.py`, `src/aquawatch/pipeline.py`.  
Policy: [`AGENTS.md`](../AGENTS.md) — never train on labels; never tune thresholds on the test window.

## Why event-level scoring

A leak is one contiguous event lasting many hours. Scoring every hour rewards flagging the same leak repeatedly and hides how many separate false alarms crews would get. Utilities care about:

| Metric | Meaning |
|---|---|
| **Leaks caught (event recall)** | Fraction of injected events with ≥1 alarm overlapping the event (or within `detect_within_hours` on long BattLeDIM/LeakDB leaks) |
| **Real ÷ judged alarms (episode precision)** | Alarm episodes that overlap a true event ÷ all judged episodes |
| **False alarms per zone-week** | Episodes that do not hit a true event, normalised by zone-weeks in the window |
| **Alarm density** | Judged episodes per zone-week (catch rate alone can look good if you alarm constantly) |
| **Time to detect** | Hours from event start to first overlapping alarm (median) |
| **95% CIs** | Exact Clopper–Pearson intervals on rates (small *n* is honest) |
| **Random baseline** | Same alarm budget / episode shape as a named detector; shows “caught” is not luck |

Point-wise precision/recall may appear as secondary columns; **do not quote them alone**.

## Protocols

### Single chronological split (`aquawatch evaluate --dataset …`)

1. Build features and fit every registered detector on rows before the dataset cutoff.
2. Score the held-out window.
3. Report the table for all methods + random matched to Isolation Forest’s budget (unless noted).

Default cutoffs: [THRESHOLDS.md](THRESHOLDS.md) / `configs/default.toml`.

### Walk-forward (`--protocol walk-forward`)

From `[walk_forward]` in config (default: 42 train / 14 val / 14 test / step 14, budget 1 alarm per zone-week):

1. For each fold, fit on history before the validation window.
2. **Tune thresholds on validation only**, label-free, to stay within the alarm budget ([ADR 0002](adr/0002-label-free-threshold-tuning.md)).
3. Score the next unseen test window; pool folds.

### Ablation (`aquawatch ablation`)

Walk-forward comparison of IF flow-only vs +pressure vs +persistence vs CUSUM vs Vote vs random. Answers “did this ingredient help?” without becoming the new default unless it beats the baseline on the evidence.

### Benchmarks

BattLeDIM / LeakDB use the same detectors and event metrics (often with `detect_within_hours = 168`). They are **not** reimplementations of competition scorers. See [BATTLEDIM.md](BATTLEDIM.md), [LEAKDB.md](LEAKDB.md).

Halifax DMA1 has **no leak ground truth** — quote false alarms per zone-week only ([HALIFAX.md](HALIFAX.md)).

## Commands

```bash
aquawatch evaluate --dataset simulated
aquawatch evaluate --dataset simulated --protocol walk-forward
aquawatch evaluate --dataset intermittent
aquawatch evaluate --dataset demo
aquawatch ablation --dataset simulated
aquawatch evaluate --dataset battledim --profile rolling   # after fetch+prepare
aquawatch evaluate --dataset leakdb --profile rolling
```

Optional: `--explain` rewrites the plain scorecard summary with Grok + RAG (needs key; not walk-forward).

## Where numbers are published

| Surface | Content |
|---|---|
| [`README.md`](../README.md) | Held-out `simulated` headline table |
| [`data/simulated/DATASHEET.md`](../data/simulated/DATASHEET.md) | Full WNTR + intermittent + ablation tables |
| [`data/AquaWatch_Data_Notes.md`](../data/AquaWatch_Data_Notes.md) | Demo CSV table |
| [MODEL_CARD.md](MODEL_CARD.md) | Condensed multi-test summary |
| App **How well it works** | Live scorecard for the loaded window |
| `tests/golden/event_results.json` | Locked regression snapshot |

## Golden results policy

- `tests/test_golden_results.py` fails if held-out event metrics move without an intentional update.
- If a change is **meant** to move results:  
  `python -m pytest tests/test_golden_results.py --update-golden`  
  and explain why in the PR / contribution log.
- Do **not** weaken the golden test to make an accidental regression pass.

## Honesty checklist when quoting results

1. Name the dataset and protocol (`simulated` split vs walk-forward vs intermittent).
2. Quote catch count **with** false alarms/zone-week (and preferably CI).
3. Compare to the random baseline at the same budget.
4. Say the data is simulated (or public benchmark), not NWC field proof.
5. Never claim “leak confirmed”, water savings, or NWC endorsement from these numbers.
