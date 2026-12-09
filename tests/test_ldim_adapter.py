"""LDIMBenchmark adapter: frame mapping and skip-without-data behaviour."""

from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest

from aquawatch import config
from aquawatch.detectors import FlowRule
from aquawatch.ldim_adapter import (
    LocalLDIMMethodBase,
    aquawatch_frame_from_sensors,
    aquawatch_ldim_methods,
    battledim_prepared,
    episodes_to_leakage_results,
    make_ldim_method,
    run_ldim_benchmark,
    sensors_from_aquawatch_frame,
)


def test_roundtrip_sensors_to_aquawatch_frame():
    idx = pd.date_range("2019-01-01", periods=6, freq="h")
    flows = {"a": pd.DataFrame({"v": [10.0, 11, 12, 13, 14, 15]}, index=idx)}
    pressures = {"p": pd.DataFrame({"v": [40.0, 41, 42, 43, 44, 45]}, index=idx)}
    frame = aquawatch_frame_from_sensors(flows, pressures, zone="Z1")
    assert list(frame["zone"].unique()) == ["Z1"]
    assert len(frame) == 6
    assert frame["flow_index"].iloc[0] == pytest.approx(10.0)
    assert frame["pressure_index"].iloc[-1] == pytest.approx(45.0)
    back_f, back_p = sensors_from_aquawatch_frame(frame)
    assert "flow_Z1" in back_f and "pressure_Z1" in back_p


def test_sum_multiple_flow_sensors():
    idx = pd.date_range("2019-01-01", periods=3, freq="h")
    flows = {
        "p227": pd.DataFrame({"v": [70.0, 70, 70]}, index=idx),
        "p235": pd.DataFrame({"v": [30.0, 30, 30]}, index=idx),
    }
    frame = aquawatch_frame_from_sensors(flows, None)
    assert (frame["flow_index"] == 100.0).all()


def test_episodes_to_leakage_results():
    episodes = pd.DataFrame(
        {
            "zone": ["L-Town"],
            "start": [pd.Timestamp("2019-06-01 03:00")],
            "end": [pd.Timestamp("2019-06-01 08:00")],
            "hours": [6],
        }
    )
    results = episodes_to_leakage_results(episodes)
    assert len(results) == 1
    assert results[0]["leak_pipe_id"] == "L-Town"
    assert results[0]["leak_time_start"].year == 2019


def test_local_wrappers_construct():
    methods = aquawatch_ldim_methods()
    assert len(methods) == 6
    assert all(isinstance(m, LocalLDIMMethodBase) or hasattr(m, "detect_offline") for m in methods)
    assert methods[0].name.startswith("aquawatch-")


def test_wrapper_prepare_and_detect_on_tiny_frames():
    # Two full weeks so weekday and weekend slots exist in the day_type profile.
    idx = pd.date_range("2026-01-05", periods=24 * 14, freq="h")  # Mon start
    train = pd.DataFrame(
        {
            "timestamp": idx,
            "zone": "Z1",
            "flow_index": 50.0 + (idx.hour * 0.5),
            "pressure_index": 40.0,
            "simulated_leak_label": 0,
            "simulated_event_id": "",
            "hour": idx.hour,
        }
    )
    later_idx = pd.date_range("2026-01-19", periods=24, freq="h")  # next Monday
    later = pd.DataFrame(
        {
            "timestamp": later_idx,
            "zone": "Z1",
            "flow_index": 80.0,  # step up
            "pressure_index": 35.0,
            "simulated_leak_label": 0,
            "simulated_event_id": "",
            "hour": later_idx.hour,
        }
    )
    flows_t, press_t = sensors_from_aquawatch_frame(train)
    flows_e, press_e = sensors_from_aquawatch_frame(later)
    train_b = SimpleNamespace(flows=flows_t, pressures=press_t, demands={}, levels={}, model=None, dmas={})
    eval_b = SimpleNamespace(flows=flows_e, pressures=press_e, demands={}, levels={}, model=None, dmas={})
    method = make_ldim_method(FlowRule)()
    method.prepare(train_b)
    found = method.detect_offline(eval_b)
    assert isinstance(found, list)


def test_run_ldim_skips_without_battledim(monkeypatch, capsys):
    monkeypatch.setattr("aquawatch.ldim_adapter.battledim_prepared", lambda: False)
    assert run_ldim_benchmark() == 1
    assert "BattLeDIM" in capsys.readouterr().out


@pytest.mark.skipif(not battledim_prepared(), reason="BattLeDIM not downloaded and prepared")
def test_ldim_cli_path_on_real_battledim():
    from aquawatch.data_loader import chronological_split, load_sensor_csv
    from aquawatch.settings import get_settings

    df = load_sensor_csv(config.BATTLEDIM_CSV)
    train, _test = chronological_split(df, get_settings().dataset("battledim").cutoff)
    smoke = train.sort_values("timestamp")
    flows_t, press_t = sensors_from_aquawatch_frame(smoke.iloc[: 24 * 21])
    flows_e, press_e = sensors_from_aquawatch_frame(smoke.iloc[24 * 21 : 24 * 28])
    train_b = SimpleNamespace(flows=flows_t, pressures=press_t, demands={}, levels={}, model=None, dmas={})
    eval_b = SimpleNamespace(flows=flows_e, pressures=press_e, demands={}, levels={}, model=None, dmas={})
    method = make_ldim_method(FlowRule)()
    method.prepare(train_b)
    found = method.detect_offline(eval_b)
    assert isinstance(found, list)
