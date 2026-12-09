"""LeakDB Hanoi convert path — synthetic scenario tree (no network download)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from aquawatch import config
from aquawatch.leakdb import (
    convert,
    convert_scenario,
    list_scenario_dirs,
    read_scenario_events,
    recommended_cutoff,
)


def _write_value_csv(path: Path, index: pd.DatetimeIndex, value: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"Timestamp": index, "Value": value}).to_csv(path, index=False)


@pytest.fixture()
def tiny_leakdb(tmp_path: Path) -> Path:
    """Two short scenarios with demands, pressures, labels, and one leak info file."""
    root = tmp_path / "Hanoi_CMH"
    idx = pd.date_range("2018-01-01", periods=48, freq="30min")  # 24 hours
    for sid, leak in ((1, True), (2, False)):
        scen = root / f"Scenario-{sid}"
        _write_value_csv(scen / "Demands" / "Node_1.csv", idx, 10.0)
        _write_value_csv(scen / "Demands" / "Node_2.csv", idx, 5.0)
        _write_value_csv(scen / "Pressures" / "Node_1.csv", idx, 40.0)
        _write_value_csv(scen / "Pressures" / "Node_2.csv", idx, 50.0)
        labels = [1 if leak and i >= 24 else 0 for i in range(len(idx))]
        pd.DataFrame({"Timestamp": idx, "Value": labels}).to_csv(scen / "Labels.csv", index=False)
        if leak:
            _write_value_csv(scen / "Leaks" / "Leak_1_demand.csv", idx, 2.0)
            info = scen / "Leaks" / "Leak_1_info.csv"
            info.parent.mkdir(parents=True, exist_ok=True)
            info.write_text(
                "Parameter,Value\n"
                "Leak Start Time,2018-01-01 12:00:00\n"
                "Leak End Time,2018-01-01 23:30:00\n"
                "Leak Type,abrupt\n"
                "Leak Diameter,0.05\n",
                encoding="utf-8",
            )
    return root


def test_list_scenario_dirs_sorted(tiny_leakdb: Path):
    dirs = list_scenario_dirs(tiny_leakdb)
    assert [d.name for d in dirs] == ["Scenario-1", "Scenario-2"]


def test_convert_scenario_sums_demands_and_median_pressure(tiny_leakdb: Path):
    readings, events = convert_scenario(tiny_leakdb / "Scenario-1", 1)
    assert (readings["zone"] == "Hanoi").all()
    assert len(readings) == 24  # hourly from 30-min
    # Demands 10+5 plus leak demand 2
    assert readings["flow_index"].iloc[0] == pytest.approx(17.0)
    assert readings["pressure_index"].iloc[0] == pytest.approx(45.0)
    assert not events.empty
    assert events.iloc[0]["kind"] == "abrupt"
    assert readings["simulated_leak_label"].sum() > 0


def test_convert_concatenates_scenarios_on_synthetic_timeline(tiny_leakdb: Path):
    readings, events = convert(tiny_leakdb, max_scenarios=2, zip_path=Path("missing.zip"))
    assert len(readings) == 48
    assert readings["timestamp"].is_monotonic_increasing
    assert readings["timestamp"].min() == pd.Timestamp("2017-01-01")
    assert len(events) == 1
    mid = recommended_cutoff(readings)
    assert mid.startswith("2017-")


def test_read_scenario_events_empty_without_leaks(tiny_leakdb: Path):
    events = read_scenario_events(tiny_leakdb / "Scenario-2", 2)
    assert events.empty


def test_leakdb_paths_configured():
    assert "leakdb" in str(config.LEAKDB_DIR).lower()
    assert config.LEAKDB_CSV.name.endswith(".csv")
