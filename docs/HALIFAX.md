# Testing AquaWatch on Halifax DMA1 (4TU)

## What this pack is
Public **real** district-metered-area (DMA) hourly flow and pressure from Halifax Water (Canada), released as research data for an on-line pipe-burst warning study. AquaWatch uses it as an **unlabelled** field-shaped check: do the detectors stay quiet enough on ordinary operations?

> Henriques da Silva, R., Schmidt, A. M., Duchesne, S., & Fortin St-Gelais, N. (2022). *Data underlying the research on On-line warning system for pipe burst using Bayesian dynamic linear models.* Version 3. 4TU.ResearchData. https://doi.org/10.4121/17169383.v3  
> Licence: CC BY 4.0. Landing page: [4TU article 17169383](https://data.4tu.nl/articles/dataset/Data_underlying_the_research_on_On-line_warning_system_for_pipe_burst_using_Bayesian_dynamic_linear_models/17169383).

## What AquaWatch downloads
Only the three files needed for zone-level hourly readings (into gitignored `data/external/halifax/raw/`):

| File | Role |
|---|---|
| `dates.txt` | Calendar days 2015-01-01 … 2016-12-31 |
| `dma1_flow.txt` | Hourly DMA1 inflow (m³/h) |
| `dma1_pressure.txt` | Hourly DMA1 pressure (psi) |

Temperature, weekday dummies, and the authors’ R script are **not** fetched.

```bash
aquawatch halifax fetch
aquawatch halifax prepare
aquawatch evaluate --dataset halifax --profile rolling
```

## How it maps onto AquaWatch
| AquaWatch | Halifax pack |
|---|---|
| One zone `Halifax_DMA1` | DMA1 only |
| `flow_index` | Published m³/h |
| `pressure_index` | psi → metres of head (`× 0.70307…`) |
| Hourly rows | Day × hour matrices flattened |
| Leak labels / events | **None** — always `0` / empty |

Default chronological cutoff in `configs/default.toml`: train on 2015, hold out from `2016-01-01`.

## Honesty boundary
- This is **not** NWC telemetry and **not** a labelled leak benchmark.
- AquaWatch **cannot** report “leaks caught” here. Quote **false alarms per zone-week** (alarm density) and treat alarms as *investigate*.
- Results are **not** a replication of the authors’ Bayesian DLM warning system.
- Do not claim real-world accuracy, water savings, or utility endorsement from this pack.

## Related datasets
Simulated labelled runs: [DATASETS.md](DATASETS.md). Public leak benchmarks with ground truth: [BATTLEDIM.md](BATTLEDIM.md), [LEAKDB.md](LEAKDB.md).
