# Testing AquaWatch on LeakDB (Hanoi demo)

## What LeakDB is
LeakDB (Leakage Diagnosis Benchmark) is a KIOS Research dataset of many artificially created leak scenarios on water networks (Net1, Hanoi, and others), with a MATLAB scoring toolkit for detection algorithms.

> Vrachimis, S. G., Kyriakou, M. S., Eliades, D. G., & Polycarpou, M. M. (2018). *LeakDB: A benchmark dataset for leakage diagnosis in water distribution networks.* In Proc. of WDSA / CCWI Joint Conference.  
> Dataset: [GitHub KIOS-Research/LeakDB](https://github.com/KIOS-Research/LeakDB), Zenodo (full dump ~14 GB). Licence: CC BY 4.0.

## What AquaWatch downloads
**Not** the full Zenodo archive. AquaWatch fetches the **Hanoi demo pack** used by the LeakDB example UI:

`CCWI-WDSA2018/Benchmarks/Hanoi_CMH.zip` (~80 MB) from the LeakDB GitHub repo into gitignored `data/external/leakdb/`.

```bash
aquawatch leakdb fetch
aquawatch leakdb prepare                 # first 20 scenarios (default)
aquawatch leakdb prepare --max-scenarios 50
aquawatch evaluate --dataset leakdb --profile rolling
aquawatch ldim --dataset leakdb
```

## How it maps onto AquaWatch
| AquaWatch | LeakDB Hanoi scenario |
|---|---|
| One zone `Hanoi` | Network-aggregate (not pipe localisation) |
| `flow_index` | Sum of node Demands + leak demand series |
| `pressure_index` | Median of node Pressures |
| Hourly means | From 30-minute CSVs |
| Events | From `Leaks/*_info.csv` (start/end); labels only for scoring |

Scenarios are concatenated on a continuous synthetic timeline starting `2017-01-01` so chronological train/test cutoffs work. Prepare prints a suggested midpoint cutoff; `[datasets.leakdb]` in `configs/default.toml` holds the default.

## Honesty boundary
- AquaWatch runs **its own detectors** (flow/pressure rules, night flow, CUSUM, Isolation Forest, …).
- Results are **not** the LeakDB MATLAB scoring algorithm and are **not** comparable to published LeakDB algorithm tables without matching their metrics and sensor setup.
- A warning still means **investigate**, not leak confirmed. Data remain simulated.

## Related benchmarks
For L-Town / BattLeDIM 2020 (ASCE special collection), see [BATTLEDIM.md](BATTLEDIM.md). For an unlabelled real DMA pack, see [HALIFAX.md](HALIFAX.md).
