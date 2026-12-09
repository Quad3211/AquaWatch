"""Tests for the baseline detectors in src/baseline.py.

Owner: Nicholas Smalling
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from aquawatch import config
from aquawatch.baseline import (
    cusum_arl0_hours,
    cusum_statistic,
    night_flow_scores,
    predict_cusum,
    predict_flow_pressure_rule,
    predict_night_flow,
)
from aquawatch.data_loader import chronological_split, load_sensor_csv
from aquawatch.metrics import RANDOM_NAME, compare_methods
from aquawatch.pipeline import score_all_methods
from aquawatch.settings import get_settings

ROOT = Path(__file__).resolve().parents[1]


def _hourly(days: int, start: str = "2026-01-05", zone: str = "Zone 01") -> pd.DataFrame:
    """Steady, slightly noisy synthetic zone: flow 50, pressure 60."""
    rng = np.random.default_rng(0)
    ts = pd.date_range(start, periods=days * 24, freq="h")
    return pd.DataFrame(
        {
            "zone": zone,
            "timestamp": ts,
            "flow_index": 50 + rng.normal(0, 1, len(ts)),
            "pressure_index": 60 + rng.normal(0, 0.2, len(ts)),
            "flow_rel_dev": rng.normal(0, 0.02, len(ts)),
            "pressure_dev": rng.normal(0, 0.2, len(ts)),
        }
    )


def test_cusum_flags_a_small_lasting_rise_but_not_noise():
    train, test = _hourly(14), _hourly(7, start="2026-01-19")
    assert predict_cusum(train, test).sum() == 0  # pure noise: no alarms

    # A 4% rise (2 SDs per hour) lasting a day: too small for a one-hour rule,
    # but CUSUM builds up evidence and alarms within the day.
    leak = test.copy()
    window = leak["timestamp"].between("2026-01-21 00:00", "2026-01-21 23:00")
    leak.loc[window, "flow_rel_dev"] += 0.04
    alarms = predict_cusum(train, leak)
    assert alarms[window].sum() > 0
    assert alarms[~window & (leak["timestamp"] < "2026-01-21")].sum() == 0


def test_flow_pressure_rule_needs_both_signals():
    train, test = _hourly(14), _hourly(2, start="2026-01-19")
    flow_only = test.assign(flow_rel_dev=0.2, pressure_dev=0.0)  # pressure exactly normal
    both = flow_only.assign(pressure_dev=-2.0)
    assert predict_flow_pressure_rule(train, flow_only).sum() == 0
    assert predict_flow_pressure_rule(train, both).sum() == len(test)


def test_night_flow_flags_raised_nights_only():
    history, test = _hourly(21), _hourly(7, start="2026-01-26")
    leak = test.copy()
    night = leak["timestamp"].dt.normalize() == pd.Timestamp("2026-01-28")
    leak.loc[night, "flow_index"] += 10  # +20% for the whole day
    alarms = predict_night_flow(history, leak)
    flagged_hours = set(leak.loc[alarms == 1, "timestamp"].dt.hour)
    assert flagged_hours == set(get_settings().night_flow.hours)
    assert (leak.loc[alarms == 1, "timestamp"].dt.normalize() == pd.Timestamp("2026-01-28")).all()
    assert predict_night_flow(history, test).sum() == 0


def test_night_flow_lag_keeps_spike_out_of_near_term_baseline():
    """A one-night spike must not enter the baseline of nights still inside the lag."""
    history = _hourly(40, start="2026-01-01")
    test = _hourly(20, start="2026-02-10")
    spike_day = pd.Timestamp("2026-02-12")
    leak = test.copy()
    leak.loc[leak["timestamp"].dt.normalize() == spike_day, "flow_index"] += 30
    # Score with lag=7: a night 2 days after the spike still uses baseline ending before the spike.
    scores = night_flow_scores(history, leak, baseline_lag_nights=7, lookback_nights=14)
    after = leak["timestamp"].dt.normalize() == spike_day + pd.Timedelta(days=2)
    night_hrs = set(get_settings().night_flow.hours)
    after_night = after & leak["timestamp"].dt.hour.isin(night_hrs)
    # Without lag the poisoned baseline would lower the score; with lag, quiet nights stay near 0.
    assert float(scores.loc[after_night].abs().max()) < 0.5


def test_cusum_holds_statistic_on_supply_mask():
    train, test = _hourly(14), _hourly(3, start="2026-01-19")
    test = test.assign(supply_off=False, refill=False)
    # Large positive z for one hour that is marked refill: S must not move.
    hour0 = test.index[0]
    test.loc[hour0, "flow_rel_dev"] = 5.0
    test.loc[hour0, "refill"] = True
    held = cusum_statistic(train.assign(supply_off=False, refill=False), test, hold_on_supply_mask=True)
    assert held.iloc[0] == 0.0
    moved = cusum_statistic(train, test.assign(refill=False), hold_on_supply_mask=True)
    assert moved.iloc[0] > 0.0


def test_cusum_arl0_is_finite_and_long():
    arl = cusum_arl0_hours(n_runs=200, max_hours=20_000)
    assert np.isfinite(arl) and arl > 100


@pytest.fixture(scope="module")
def simulated_ladder():
    df = load_sensor_csv(config.SIM_CSV)
    train, test = chronological_split(df, get_settings().dataset("simulated").cutoff)
    return compare_methods(score_all_methods(train, test)).set_index("method")


def test_every_detector_beats_random_on_simulated_data(simulated_ladder):
    rand = simulated_ladder.loc[RANDOM_NAME]
    for method in ["Flow + pressure rule", "Night flow (MNF)", "CUSUM on flow", "Isolation Forest"]:
        row = simulated_ladder.loc[method]
        assert row["events_detected"] >= 15, method
        assert row["false_alarms_per_zone_week"] < 1.0, method
        assert row["episode_precision"] > rand["episode_precision"] + 0.3, method
