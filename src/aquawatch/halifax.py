"""Convert the Halifax Water DMA pack (4TU) into AquaWatch's reading format.

Source pack: Henriques da Silva et al. (2022), 4TU.ResearchData DOI
10.4121/17169383 — hourly DMA flow (m³/h) and pressure (psi) for one district
metered area, 2015-01-01 through 2016-12-31. **No leak / burst labels** are
published with the files AquaWatch downloads.

How it maps onto AquaWatch:

- **One zone, ``Halifax_DMA1``.** Day × hour matrices become hourly rows.
- ``flow_index`` keeps published m³/h values.
- ``pressure_index`` converts psi → metres of head (``× PSI_TO_METRES_HEAD``).
- ``simulated_leak_label`` / ``simulated_event_id`` are always empty (0 / "") —
  evaluation can only report alarm density, not leaks caught.

    aquawatch halifax prepare
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from aquawatch import config
from aquawatch.errors import DataError

ZONE = "Halifax_DMA1"
# 1 psi = 6894.757293168 Pa; metres head = P / (1000 kg/m³ × 9.80665 m/s²).
PSI_TO_METRES_HEAD = 6894.757293168 / (1000.0 * 9.80665)

FLOW_NAME = "dma1_flow.txt"
PRESSURE_NAME = "dma1_pressure.txt"
DATES_NAME = "dates.txt"


def load_raw_matrices(
    raw_dir: Path | None = None,
) -> tuple[pd.DatetimeIndex, pd.DataFrame, pd.DataFrame]:
    """Return (dates, flow_m3h, pressure_psi) day×hour frames from the 4TU text files."""
    raw_dir = raw_dir or config.HALIFAX_RAW_DIR
    dates_path = raw_dir / DATES_NAME
    flow_path = raw_dir / FLOW_NAME
    press_path = raw_dir / PRESSURE_NAME
    for path in (dates_path, flow_path, press_path):
        if not path.is_file():
            raise DataError(
                f"{path} not found. Run `aquawatch halifax fetch` first "
                "(downloads DMA1 flow/pressure/dates from 4TU.ResearchData)."
            )

    dates = pd.read_csv(dates_path, header=None, skiprows=1, names=["date"])
    date_index = pd.to_datetime(dates["date"], errors="coerce")
    if date_index.isna().any():
        raise DataError(f"Unparseable dates in {dates_path}")

    flow = pd.read_csv(flow_path, header=None, sep=r"\s+", skiprows=1, engine="python")
    press = pd.read_csv(press_path, header=None, sep=r"\s+", skiprows=1, engine="python")
    if flow.shape != press.shape:
        raise DataError(f"Flow shape {flow.shape} != pressure shape {press.shape}")
    if flow.shape[1] != 24:
        raise DataError(f"Expected 24 hourly columns, got {flow.shape[1]}")
    if len(date_index) != len(flow):
        raise DataError(f"Date rows ({len(date_index)}) do not match flow rows ({len(flow)})")
    return pd.DatetimeIndex(date_index), flow.astype(float), press.astype(float)


def convert(raw_dir: Path | None = None) -> pd.DataFrame:
    """Hourly AquaWatch readings for Halifax DMA1 (no leak labels)."""
    dates, flow, press = load_raw_matrices(raw_dir)
    rows: list[dict[str, object]] = []
    for day_i, day in enumerate(dates):
        for hour in range(24):
            ts = pd.Timestamp(day) + pd.Timedelta(hours=hour)
            rows.append(
                {
                    "timestamp": ts,
                    "zone": ZONE,
                    "flow_index": float(flow.iloc[day_i, hour]),
                    "pressure_index": float(press.iloc[day_i, hour]) * PSI_TO_METRES_HEAD,
                    "hour": hour,
                    "simulated_leak_label": 0,
                    "simulated_event_id": "",
                }
            )
    readings = pd.DataFrame(rows)
    readings["flow_index"] = readings["flow_index"].round(3)
    readings["pressure_index"] = readings["pressure_index"].round(3)
    return readings


def recommended_cutoff(readings: pd.DataFrame) -> str:
    """ISO date at the calendar year boundary preferred for this pack (2016-01-01).

    Falls back to the midpoint of the timeline when the pack does not cover 2016.
    """
    ts = pd.to_datetime(readings["timestamp"])
    year_split = pd.Timestamp("2016-01-01")
    if ts.min() < year_split <= ts.max():
        return "2016-01-01"
    mid = ts.quantile(0.5)
    return pd.Timestamp(mid).strftime("%Y-%m-%d")


__all__ = [
    "DATES_NAME",
    "FLOW_NAME",
    "PRESSURE_NAME",
    "PSI_TO_METRES_HEAD",
    "ZONE",
    "convert",
    "load_raw_matrices",
    "recommended_cutoff",
]
