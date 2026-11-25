"""Intermittent supply: lock-offs and refill surges (build guide B2).

Owner: Nickel Small

Many NWC zones run on supply schedules or drought lock-offs. While supply is
off the inlet meter reads (almost) zero; when it returns, rooftop tanks refill
and inflow surges for a few hours. To a detector that only knows "usual flow
for this hour", the surge looks exactly like a burst. This module marks:

- ``supply_off``: supply is cut. Taken from a ``supply_on`` column when the
  data has one (the utility's schedule); otherwise inferred: flow at or below
  ``[supply] off_flow_fraction`` of the zone's typical flow for between
  ``min_off_hours`` and ``max_off_hours`` consecutive hours. Longer zero runs
  are left to sensor health as a dead meter, not a supply cut.
- ``refill``: the first ``[supply] refill_hours`` hours after supply returns.

Both are masked: they are left out of the expected-flow profile and of training,
no leak alarm is raised on them, and they are not reported as sensor faults.
The cost: a leak that starts during a cut or a refill is only seen once the
refill window has passed.
"""

from __future__ import annotations

import pandas as pd

from aquawatch.settings import get_settings


def _off_runs(flags: pd.Series, zone: pd.Series) -> pd.Series:
    """Length of each run of consecutive True values per zone (0 for False rows)."""
    change = flags.ne(flags.groupby(zone).shift()) | zone.ne(zone.shift())
    run_id = change.cumsum()
    lengths = run_id.map(run_id.value_counts())
    return lengths.where(flags, 0)


def supply_status(frame: pd.DataFrame) -> pd.DataFrame:
    """Columns ``supply_off`` and ``refill`` (bool), aligned to ``frame``'s index.

    ``frame`` needs zone, timestamp and flow_index (raw readings, not masked).
    """
    cfg = get_settings().supply
    ordered = frame.sort_values(["zone", "timestamp"])
    zone = ordered["zone"]
    if "supply_on" in ordered.columns:
        off = ordered["supply_on"].astype(int).eq(0)
    else:
        typical = ordered.groupby("zone")["flow_index"].transform(lambda f: f[f > 0].median())
        low = ordered["flow_index"] <= cfg.off_flow_fraction * typical
        run = _off_runs(low, zone)
        off = low & run.between(cfg.min_off_hours, cfg.max_off_hours)

    refill = pd.Series(False, index=ordered.index)
    previous_off = off.groupby(zone).shift(fill_value=False)
    reopened = (~off) & previous_off
    for step in range(cfg.refill_hours):
        refill |= reopened.groupby(zone).shift(step, fill_value=False) & ~off
    status = pd.DataFrame({"supply_off": off.astype(bool), "refill": refill.astype(bool)})
    return status.reindex(frame.index)


def mask_supply_rows(frame: pd.DataFrame, masked: pd.Series) -> pd.DataFrame:
    """Copy of ``frame`` with flow and pressure blanked (NaN) on masked rows.

    Blank values are skipped by the expected-flow medians and give unknown
    deviations, so the rows neither shape the baseline nor raise alarms.
    """
    out = frame.copy()
    out.loc[masked, ["flow_index", "pressure_index"]] = float("nan")
    return out
