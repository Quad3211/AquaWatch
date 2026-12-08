"""LDIMBenchmark-compatible wrappers around AquaWatch detectors.

PyPI ``ldimbenchmark`` (≤0.2.67) requires ``pandas<2`` and ``wntr`` 0.5.x, which
conflict with AquaWatch's ``pandas>=2`` and the simulate group's WNTR 1.5 pin.
This module therefore ships a **local** ``LDIMMethodBase``-shaped API (same
``prepare`` / ``detect_offline`` contract) so detectors can still be exercised
against prepared BattLeDIM data via ``aquawatch ldim`` without that package.

If a future ``ldimbenchmark`` release relaxes those pins, ``make_ldim_method``
will prefer the upstream base class when importable.
"""

from __future__ import annotations

import importlib.util
from abc import ABC, abstractmethod
from typing import Any

import pandas as pd

from aquawatch import config
from aquawatch.detectors import (
    Cusum,
    FlowPressureRule,
    FlowRule,
    IsolationForestDetector,
    IsolationForestNeighbours,
    NightFlow,
)
from aquawatch.metrics import alarm_episodes
from aquawatch.pipeline import fit_detectors, score_with
from aquawatch.settings import get_settings

# Detectors that only need flow (and optional pressure) — subset of REGISTRY.
_LDIM_DETECTORS: tuple[type, ...] = (
    FlowRule,
    FlowPressureRule,
    NightFlow,
    Cusum,
    IsolationForestDetector,
    IsolationForestNeighbours,
)


def ldimbenchmark_available() -> bool:
    """True when the optional upstream ``ldimbenchmark`` package can be imported."""
    return importlib.util.find_spec("ldimbenchmark") is not None


def battledim_prepared() -> bool:
    """True when AquaWatch BattLeDIM hourly CSV + events exist locally."""
    return config.BATTLEDIM_CSV.exists() and config.BATTLEDIM_EVENTS_CSV.exists()


def leakdb_prepared() -> bool:
    """True when AquaWatch LeakDB hourly CSV + events exist locally."""
    return config.LEAKDB_CSV.exists() and config.LEAKDB_EVENTS_CSV.exists()


class LocalLDIMMethodBase(ABC):
    """Minimal stand-in for ``ldimbenchmark.LDIMMethodBase`` (same method names)."""

    def __init__(self, name: str, version: str, metadata: dict[str, Any]) -> None:
        self.name = name
        self.version = version
        self.metadata = metadata
        self.hyperparameters: dict[str, Any] = {
            hp["name"]: hp.get("default") for hp in metadata.get("hyperparameters", [])
        }

    @abstractmethod
    def prepare(self, training_data: Any = None) -> None:
        raise NotImplementedError

    @abstractmethod
    def detect_offline(self, data: Any) -> list[dict[str, Any]]:
        raise NotImplementedError

    def detect_online(self, evaluation_data: Any) -> dict[str, Any] | None:
        return None


def aquawatch_frame_from_sensors(
    flows: dict[str, pd.DataFrame] | pd.DataFrame,
    pressures: dict[str, pd.DataFrame] | pd.DataFrame | None = None,
    *,
    zone: str = "L-Town",
) -> pd.DataFrame:
    """Hourly AquaWatch schema from LDIM-style flow / pressure sensor tables.

    Each sensor value is a DataFrame (or Series) indexed by timestamp with one
    value column. Multiple flow sensors are summed; pressures use the median.
    """
    flow_total = _combine_sensors(flows, how="sum")
    if pressures is None or (isinstance(pressures, dict) and not pressures):
        pressure = pd.Series(50.0, index=flow_total.index, dtype=float)
    else:
        pressure = _combine_sensors(pressures, how="median")
    index = flow_total.index.union(pressure.index).sort_values()
    flow_h = flow_total.reindex(index).interpolate(limit_direction="both")
    press_h = pressure.reindex(index).interpolate(limit_direction="both")
    if len(index) > 1:
        delta = (index[1] - index[0]).total_seconds()
        if delta < 3500:
            flow_h = flow_h.resample("h").mean()
            press_h = press_h.resample("h").mean()
    frame = pd.DataFrame(
        {
            "timestamp": flow_h.index,
            "zone": zone,
            "flow_index": flow_h.to_numpy(dtype=float),
            "pressure_index": press_h.reindex(flow_h.index).to_numpy(dtype=float),
            "simulated_leak_label": 0,
            "simulated_event_id": "",
        }
    )
    frame["hour"] = pd.to_datetime(frame["timestamp"]).dt.hour.astype(int)
    return frame.reset_index(drop=True)


def sensors_from_aquawatch_frame(
    frame: pd.DataFrame,
) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame]]:
    """One flow + one pressure sensor dict suitable for LDIM ``BenchmarkData`` fields."""
    ordered = frame.sort_values("timestamp")
    flows: dict[str, pd.DataFrame] = {}
    pressures: dict[str, pd.DataFrame] = {}
    for zone, group in ordered.groupby("zone"):
        idx = pd.DatetimeIndex(pd.to_datetime(group["timestamp"]))
        flows[f"flow_{zone}"] = pd.DataFrame({"value": group["flow_index"].to_numpy()}, index=idx)
        pressures[f"pressure_{zone}"] = pd.DataFrame({"value": group["pressure_index"].to_numpy()}, index=idx)
    return flows, pressures


def episodes_to_leakage_results(episodes: pd.DataFrame) -> list[dict[str, Any]]:
    """Map AquaWatch alarm episodes to LDIM ``BenchmarkLeakageResult``-shaped dicts."""
    results: list[dict[str, Any]] = []
    for ep in episodes.itertuples():
        start = pd.Timestamp(ep.start).to_pydatetime()
        end = pd.Timestamp(ep.end).to_pydatetime()
        results.append(
            {
                "leak_pipe_id": getattr(ep, "zone", None),
                "leak_time_start": start,
                "leak_time_end": end,
                "leak_time_peak": start,
                "leak_area": 0.0,
                "leak_diameter": 0.0,
                "leak_max_flow": 0.0,
                "description": f"AquaWatch alarm episode in zone {ep.zone}",
            }
        )
    return results


def _combine_sensors(sensors: dict[str, pd.DataFrame] | pd.DataFrame, *, how: str) -> pd.Series:
    if isinstance(sensors, pd.DataFrame):
        series = sensors.iloc[:, 0] if sensors.shape[1] else sensors.squeeze()
        return series.astype(float)
    columns: list[pd.Series] = []
    for _name, table in sensors.items():
        if isinstance(table, pd.Series):
            columns.append(table.astype(float))
        else:
            columns.append(table.iloc[:, 0].astype(float))
    if not columns:
        return pd.Series(dtype=float)
    aligned = pd.concat(columns, axis=1)
    if how == "sum":
        return aligned.sum(axis=1)
    return aligned.median(axis=1)


def _frame_from_benchmark_data(data: Any, zone: str = "L-Town") -> pd.DataFrame:
    flows = getattr(data, "flows", None) or {}
    pressures = getattr(data, "pressures", None) or {}
    return aquawatch_frame_from_sensors(flows, pressures, zone=zone)


def _base_class() -> type[Any]:
    """Prefer upstream ``LDIMMethodBase`` when the package is importable."""
    if ldimbenchmark_available():
        from ldimbenchmark import LDIMMethodBase

        return LDIMMethodBase
    return LocalLDIMMethodBase


def make_ldim_method(detector_cls: Any) -> Any:
    """Build an LDIMMethodBase-compatible class that wraps one AquaWatch detector."""
    base = _base_class()
    needs_pressure = detector_cls in (FlowPressureRule, IsolationForestDetector)
    column: str = detector_cls.column
    slug = column.replace("_pred", "").replace("_", "")
    pressure_need = "optional" if needs_pressure else "ignored"
    hp_description = "Expected-flow profile (hour / day_type / rolling)."
    meta: dict[str, Any] = {
        "data_needed": {
            "pressures": pressure_need,
            "flows": "necessary",
            "levels": "ignored",
            "model": "ignored",
            "demands": "ignored",
            "structure": "ignored",
        },
        "capability": "detect",
        "paradigm": "offline",
        "extra_benefits": "AquaWatch zone-level detector; labels never used for training",
        "hyperparameters": [
            {
                "name": "profile_by",
                "description": hp_description,
                # day_type works on short / non-contiguous slices; rolling needs long history.
                "default": "day_type",
            },
        ],
    }

    class AquaWatchLDIMMethod(base):  # type: ignore[misc, valid-type]
        def __init__(self) -> None:
            # Upstream expects MethodMetadata; local base accepts a plain dict.
            if base is LocalLDIMMethodBase:
                LocalLDIMMethodBase.__init__(
                    self,
                    name=f"aquawatch-{slug}",
                    version="0.2.0",
                    metadata=meta,
                )
            else:
                from ldimbenchmark import Hyperparameter, MethodMetadata
                from ldimbenchmark.classes import MethodMetadataDataNeeded

                super().__init__(
                    name=f"aquawatch-{slug}",
                    version="0.2.0",
                    metadata=MethodMetadata(
                        data_needed=MethodMetadataDataNeeded(
                            pressures=pressure_need,
                            flows="necessary",
                            levels="ignored",
                            model="ignored",
                            demands="ignored",
                            structure="ignored",
                        ),
                        capability="detect",
                        paradigm="offline",
                        extra_benefits=meta["extra_benefits"],
                        hyperparameters=[
                            Hyperparameter(
                                name="profile_by",
                                description=hp_description,
                                value_type=str,
                                default="day_type",
                            ),
                        ],
                    ),
                )
            self._fitted: Any = None
            self._detector_cls = detector_cls
            self._pred_column = column
            self._zone = "L-Town"

        def prepare(self, training_data: Any = None) -> None:
            if training_data is None:
                self._fitted = None
                return
            train = _frame_from_benchmark_data(training_data, zone=self._zone)
            if train.empty:
                self._fitted = None
                return
            profile_by = self.hyperparameters.get("profile_by", "day_type")
            # Carve a short later stub so prepare() has a train/later split; fit uses train only.
            n_stub = min(48, max(1, len(train) // 4))
            later_stub = train.iloc[-n_stub:].copy()
            train_part = train.iloc[:-n_stub].copy() if len(train) > n_stub else train.copy()
            self._fitted = fit_detectors(train_part, later_stub, profile_by=profile_by)

        def detect_offline(self, data: Any) -> list[dict[str, Any]]:
            if self._fitted is None:
                raise RuntimeError("prepare() with training data first")
            later = _frame_from_benchmark_data(data, zone=self._zone)
            scored = score_with(self._fitted, later)
            if self._pred_column not in scored.columns:
                return []
            return episodes_to_leakage_results(alarm_episodes(scored, self._pred_column))

        def detect_online(self, evaluation_data: Any) -> dict[str, Any] | None:
            return None

    AquaWatchLDIMMethod.__name__ = f"AquaWatch_{detector_cls.__name__}"
    AquaWatchLDIMMethod.__qualname__ = AquaWatchLDIMMethod.__name__
    return AquaWatchLDIMMethod


def aquawatch_ldim_methods() -> list[Any]:
    """Instantiated LDIM wrappers for the flow/pressure REGISTRY subset."""
    return [make_ldim_method(cls)() for cls in _LDIM_DETECTORS]


def run_ldim_benchmark(dataset: str = "battledim") -> int:
    """Score AquaWatch detectors on prepared BattLeDIM or LeakDB via LDIM wrappers.

    Does not download data. Returns 0 on success, 1 when files are missing
    (with a clear message). Works without the upstream package.
    """
    if dataset == "battledim":
        if not battledim_prepared():
            print(
                f"BattLeDIM files not found under {config.BATTLEDIM_DIR}.\n"
                "  Run: aquawatch battledim fetch && aquawatch battledim prepare\n"
                "  (download is opt-in; not run in CI by default)."
            )
            return 1
        csv_path, events_path = config.BATTLEDIM_CSV, config.BATTLEDIM_EVENTS_CSV
        label = "BattLeDIM"
        honesty = "These zone-inflow results are not comparable to the official BattLeDIM leaderboard."
    elif dataset == "leakdb":
        if not leakdb_prepared():
            print(
                f"LeakDB files not found under {config.LEAKDB_DIR}.\n"
                "  Run: aquawatch leakdb fetch && aquawatch leakdb prepare\n"
                "  (download is opt-in; not run in CI by default)."
            )
            return 1
        csv_path, events_path = config.LEAKDB_CSV, config.LEAKDB_EVENTS_CSV
        label = "LeakDB (Hanoi aggregate)"
        honesty = (
            "These results use AquaWatch detectors on network-aggregate LeakDB data; "
            "they are not the LeakDB MATLAB scoring algorithm."
        )
    else:
        print(f"Unsupported dataset for aquawatch ldim: {dataset!r} (battledim|leakdb).")
        return 1

    from aquawatch.data_loader import chronological_split, load_sensor_csv
    from aquawatch.metrics import compare_methods, format_comparison
    from aquawatch.pipeline import score_all_methods

    upstream = "upstream ldimbenchmark" if ldimbenchmark_available() else "local LDIMMethodBase stand-in"
    print(f"Using {upstream}. Scoring AquaWatch detectors on prepared {label}.")
    print("Wrappers:", ", ".join(m.name for m in aquawatch_ldim_methods()))

    df = load_sensor_csv(csv_path)
    events = pd.read_csv(events_path, parse_dates=["start", "end"])
    cutoff = get_settings().dataset(dataset).cutoff
    detect_within = get_settings().dataset(dataset).detect_within_hours
    train, test = chronological_split(df, cutoff)
    scored = score_all_methods(train, test, profile_by="rolling")
    table = compare_methods(scored, events=events, detect_within_hours=detect_within)
    print(format_comparison(table).to_string(index=False))
    print(f"\nAlerts mean investigate, not leak confirmed. {honesty}")

    # Contiguous train slice for the wrapper smoke (rolling/day_type need history).
    smoke = train.sort_values("timestamp")
    smoke_train = smoke.iloc[: 24 * 21]
    smoke_eval = smoke.iloc[24 * 21 : 24 * 28]
    if len(smoke_train) < 24 or len(smoke_eval) < 24:
        print("Adapter smoke skipped (training window too short).")
        return 0
    flows, pressures = sensors_from_aquawatch_frame(smoke_train)
    eval_flows, eval_pressures = sensors_from_aquawatch_frame(smoke_eval)

    class _Bundle:
        def __init__(self, f: dict[str, pd.DataFrame], p: dict[str, pd.DataFrame]) -> None:
            self.flows = f
            self.pressures = p
            self.demands: dict[str, pd.DataFrame] = {}
            self.levels: dict[str, pd.DataFrame] = {}
            self.model = None
            self.dmas: dict[str, list[str]] = {}

    method = make_ldim_method(FlowRule)()
    method.prepare(_Bundle(flows, pressures))
    found = method.detect_offline(_Bundle(eval_flows, eval_pressures))
    print(f"Adapter smoke (Simple flow rule, contiguous week): {len(found)} leakage result(s).")
    return 0


__all__ = [
    "LocalLDIMMethodBase",
    "aquawatch_frame_from_sensors",
    "aquawatch_ldim_methods",
    "battledim_prepared",
    "episodes_to_leakage_results",
    "ldimbenchmark_available",
    "leakdb_prepared",
    "make_ldim_method",
    "run_ldim_benchmark",
    "sensors_from_aquawatch_frame",
]
