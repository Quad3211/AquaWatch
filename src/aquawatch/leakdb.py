"""Convert the LeakDB Hanoi demo pack into AquaWatch's reading format.

LeakDB (Vrachimis et al. 2018, KIOS) provides many simulated leak scenarios.
AquaWatch uses the Hanoi demo zip (``Hanoi_CMH.zip``), not the full 14 GB dump
and not the MATLAB scoring algorithms.

How it maps onto AquaWatch:

- **One zone, "Hanoi".** Per scenario, ``flow_index`` is the sum of node demands
  plus any leak demand series (delivery proxy). ``pressure_index`` is the median
  of node pressures. Readings are resampled to hourly means.
- Scenarios are concatenated on a continuous synthetic timeline so the usual
  chronological cutoff works.
- Leak events come from each scenario's ``Leaks/*_info.csv``; labels are only
  for scoring (never for training).

    aquawatch leakdb prepare
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

import pandas as pd

from aquawatch import config
from aquawatch.errors import DataError

ZONE = "Hanoi"
DEFAULT_MAX_SCENARIOS = 20
EPOCH = pd.Timestamp("2017-01-01 00:00:00")
SCENARIO_DIR = re.compile(r"^Scenario-(\d+)$", re.IGNORECASE)


def list_scenario_dirs(root: Path) -> list[Path]:
    """Scenario folders under the unzipped Hanoi tree, sorted by scenario number."""
    found: list[tuple[int, Path]] = []
    for path in root.rglob("Scenario-*"):
        if not path.is_dir():
            continue
        match = SCENARIO_DIR.match(path.name)
        if match:
            found.append((int(match.group(1)), path))
    found.sort(key=lambda item: item[0])
    # Prefer the shortest path for each id (avoid nested duplicates).
    by_id: dict[int, Path] = {}
    for num, path in found:
        prev = by_id.get(num)
        if prev is None or len(path.parts) < len(prev.parts):
            by_id[num] = path
    return [by_id[n] for n in sorted(by_id)]


def _read_value_series(path: Path) -> pd.Series:
    frame = pd.read_csv(path)
    cols = {c.lower(): c for c in frame.columns}
    if "timestamp" not in cols or "value" not in cols:
        raise DataError(f"Expected Timestamp and Value columns in {path}")
    ts = pd.to_datetime(frame[cols["timestamp"]], errors="coerce")
    values = pd.to_numeric(frame[cols["value"]], errors="coerce")
    series = pd.Series(values.to_numpy(), index=pd.DatetimeIndex(ts), dtype=float)
    return series[~series.index.isna()].sort_index()


def _sum_folder_csvs(folder: Path, *, pattern: str = "*.csv") -> pd.Series | None:
    if not folder.is_dir():
        return None
    parts: list[pd.Series] = []
    for csv_path in sorted(folder.glob(pattern)):
        if csv_path.name.lower().endswith("_info.csv"):
            continue
        try:
            parts.append(_read_value_series(csv_path))
        except DataError:
            continue
    if not parts:
        return None
    aligned = pd.concat(parts, axis=1)
    return aligned.sum(axis=1, min_count=1)


def _median_folder_csvs(folder: Path) -> pd.Series | None:
    if not folder.is_dir():
        return None
    parts: list[pd.Series] = []
    for csv_path in sorted(folder.glob("*.csv")):
        parts.append(_read_value_series(csv_path))
    if not parts:
        return None
    aligned = pd.concat(parts, axis=1)
    return aligned.median(axis=1)


def _parse_leak_info(path: Path) -> dict[str, str]:
    """Read a small LeakDB info CSV as a name→value map (flexible headers)."""
    frame = pd.read_csv(path)
    if frame.empty:
        return {}
    if frame.shape[1] >= 2 and frame.shape[0] <= 20:
        # Two-column key/value layout.
        keys = frame.iloc[:, 0].astype(str).str.strip().str.lower()
        vals = frame.iloc[:, 1].astype(str).str.strip()
        return dict(zip(keys, vals, strict=False))
    # Single-row wide layout.
    row = frame.iloc[0]
    return {str(k).strip().lower(): str(v).strip() for k, v in row.items()}


def _pick(info: dict[str, str], *names: str) -> str | None:
    for name in names:
        if name in info and info[name] and info[name].lower() not in {"nan", "none"}:
            return info[name]
    return None


def read_scenario_events(scenario_dir: Path, scenario_id: int) -> pd.DataFrame:
    """Leak events from ``Leaks/*_info.csv`` in one scenario folder."""
    leaks_dir = scenario_dir / "Leaks"
    rows: list[dict[str, object]] = []
    if not leaks_dir.is_dir():
        return pd.DataFrame(
            columns=["event_id", "zone", "start", "end", "kind", "leak_diameter_m", "scenario"]
        )
    for info_path in sorted(leaks_dir.glob("*_info.csv")):
        info = _parse_leak_info(info_path)
        start_raw = _pick(info, "leak start time", "start time", "start", "leak_start")
        end_raw = _pick(info, "leak end time", "end time", "end", "leak_end")
        if not start_raw or not end_raw:
            continue
        kind = _pick(info, "leak type", "type", "leak_type") or "unknown"
        diameter_raw = _pick(info, "leak diameter", "diameter", "leak_diameter", "leak diameter (m)")
        try:
            diameter = float(diameter_raw) if diameter_raw is not None else float("nan")
        except ValueError:
            diameter = float("nan")
        stem = info_path.stem.replace("_info", "")
        rows.append(
            {
                "event_id": f"LDB-S{scenario_id}-{stem}",
                "zone": ZONE,
                "start": pd.Timestamp(start_raw),
                "end": pd.Timestamp(end_raw),
                "kind": kind,
                "leak_diameter_m": diameter,
                "scenario": scenario_id,
            }
        )
    return pd.DataFrame(rows)


def convert_scenario(scenario_dir: Path, scenario_id: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hourly readings + events for one LeakDB scenario (original timestamps)."""
    demands = _sum_folder_csvs(scenario_dir / "Demands")
    if demands is None or demands.empty:
        raise DataError(f"No Demands CSVs in {scenario_dir}")
    leak_demand = _sum_folder_csvs(scenario_dir / "Leaks", pattern="*_demand.csv")
    flow = demands if leak_demand is None else demands.add(leak_demand, fill_value=0.0)
    pressure = _median_folder_csvs(scenario_dir / "Pressures")
    if pressure is None or pressure.empty:
        raise DataError(f"No Pressures CSVs in {scenario_dir}")

    flow_h = flow.resample("h").mean().dropna()
    press_h = pressure.resample("h").mean().reindex(flow_h.index)

    labels_path = scenario_dir / "Labels.csv"
    any_leak = pd.Series(False, index=flow_h.index)
    if labels_path.is_file():
        lab = _read_value_series(labels_path).resample("h").max().reindex(flow_h.index).fillna(0)
        any_leak = lab.astype(float) > 0.5

    events = read_scenario_events(scenario_dir, scenario_id)
    latest = pd.Series("", index=flow_h.index, dtype=object)
    for ev in events.itertuples():
        mask = (flow_h.index >= ev.start) & (flow_h.index <= ev.end)
        latest.loc[mask] = ev.event_id
        any_leak.loc[mask] = True

    readings = pd.DataFrame(
        {
            "timestamp": flow_h.index,
            "zone": ZONE,
            "flow_index": flow_h.round(3).to_numpy(),
            "pressure_index": press_h.round(3).to_numpy(),
            "hour": flow_h.index.hour,
            "simulated_leak_label": any_leak.astype(int).to_numpy(),
            "simulated_event_id": latest.where(any_leak, "").to_numpy(),
            "scenario": scenario_id,
        }
    )
    return readings, events


def _shift_timeline(
    readings: pd.DataFrame, events: pd.DataFrame, cursor: pd.Timestamp
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp]:
    """Place one scenario's clock so it starts at ``cursor``; return new cursor after it."""
    if readings.empty:
        return readings, events, cursor
    origin = pd.Timestamp(readings["timestamp"].min())
    delta = cursor - origin
    out_r = readings.copy()
    out_r["timestamp"] = pd.to_datetime(out_r["timestamp"]) + delta
    out_r["hour"] = pd.to_datetime(out_r["timestamp"]).dt.hour
    out_e = events.copy()
    if not out_e.empty:
        out_e["start"] = pd.to_datetime(out_e["start"]) + delta
        out_e["end"] = pd.to_datetime(out_e["end"]) + delta
    next_cursor = pd.Timestamp(out_r["timestamp"].max()) + pd.Timedelta(hours=1)
    return out_r, out_e, next_cursor


def ensure_extracted(zip_path: Path | None = None, raw_dir: Path | None = None) -> Path:
    """Unzip Hanoi_CMH.zip into the raw dir if needed; return ``raw_dir``."""
    zip_path = zip_path or config.LEAKDB_ZIP
    raw_dir = raw_dir or config.LEAKDB_RAW_DIR
    raw_dir.mkdir(parents=True, exist_ok=True)
    if list_scenario_dirs(raw_dir):
        return raw_dir
    if not zip_path.is_file():
        raise DataError(
            f"{zip_path} not found. Run `aquawatch leakdb fetch` first "
            "(downloads the ~80 MB Hanoi demo pack)."
        )
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(raw_dir)
    if not list_scenario_dirs(raw_dir):
        raise DataError(f"No Scenario-* folders found after extracting {zip_path} into {raw_dir}")
    return raw_dir


def convert(
    raw_dir: Path | None = None,
    *,
    max_scenarios: int = DEFAULT_MAX_SCENARIOS,
    zip_path: Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (hourly readings, events) for the first ``max_scenarios`` Hanoi scenarios."""
    root = ensure_extracted(zip_path=zip_path, raw_dir=raw_dir)
    scenarios = list_scenario_dirs(root)
    if not scenarios:
        raise DataError(f"No Scenario-* folders under {root}")
    scenarios = scenarios[: max(1, int(max_scenarios))]

    reading_parts: list[pd.DataFrame] = []
    event_parts: list[pd.DataFrame] = []
    cursor = EPOCH
    for path in scenarios:
        match = SCENARIO_DIR.match(path.name)
        sid = int(match.group(1)) if match else len(reading_parts) + 1
        readings, events = convert_scenario(path, sid)
        readings, events, cursor = _shift_timeline(readings, events, cursor)
        reading_parts.append(readings.drop(columns=["scenario"], errors="ignore"))
        if not events.empty:
            event_parts.append(events)

    if not reading_parts:
        raise DataError("No scenarios converted")
    readings = pd.concat(reading_parts, ignore_index=True)
    events = (
        pd.concat(event_parts, ignore_index=True)
        if event_parts
        else pd.DataFrame(columns=["event_id", "zone", "start", "end", "kind", "leak_diameter_m", "scenario"])
    )
    if not events.empty:
        mean_flow = float(readings["flow_index"].mean()) or 1.0
        # Diameter is not m³/h; leave peak fraction blank for LeakDB.
        events["peak_leak_m3h"] = float("nan")
        events["target_fraction_of_inflow"] = float("nan")
        _ = mean_flow  # reserved for future sizing notes
    return readings, events


def recommended_cutoff(readings: pd.DataFrame) -> str:
    """ISO date near the midpoint of the concatenated timeline."""
    mid = pd.to_datetime(readings["timestamp"]).quantile(0.5)
    return pd.Timestamp(mid).strftime("%Y-%m-%d")


__all__ = [
    "DEFAULT_MAX_SCENARIOS",
    "EPOCH",
    "ZONE",
    "convert",
    "convert_scenario",
    "ensure_extracted",
    "list_scenario_dirs",
    "read_scenario_events",
    "recommended_cutoff",
]
