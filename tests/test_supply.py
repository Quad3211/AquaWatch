"""Intermittent supply: lock-off simulation, supply detection and masking (build guide B2)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from aquawatch import config
from aquawatch.data_loader import chronological_split, load_sensor_csv
from aquawatch.detectors import METHODS
from aquawatch.metrics import compare_methods
from aquawatch.pipeline import score_all_methods
from aquawatch.settings import get_settings
from aquawatch.simulate import apply_lockoffs
from aquawatch.supply import supply_status


def test_refill_returns_the_missed_demand_after_a_cut():
    demand = np.ones(24)
    supply = np.ones(24, dtype=int)
    supply[5:11] = 0  # 6-hour cut
    out = apply_lockoffs(demand, supply, refill_hours=3)
    assert (out[5:11] == 0).all()
    assert out.sum() == pytest.approx(demand.sum())  # nothing lost, only delayed
    assert out[11] > out[12] > out[13] > 1  # front-loaded refill surge
    assert (out[14:] == 1).all()


def _zone(flows: list[float]) -> pd.DataFrame:
    ts = pd.date_range("2026-01-01", periods=len(flows), freq="h")
    return pd.DataFrame({"zone": "A", "timestamp": ts, "flow_index": flows})


def test_supply_cuts_are_inferred_but_long_zero_runs_are_left_to_sensor_health():
    cut = _zone([50.0] * 10 + [0.0] * 6 + [90.0, 70.0, 60.0, 55.0, 50.0] + [50.0] * 10)
    status = supply_status(cut)
    assert status["supply_off"].tolist()[10:16] == [True] * 6
    assert status["refill"].tolist()[16:20] == [True] * 4  # refill_hours = 4
    assert not status["refill"].iloc[20:].any()
    dead = _zone([50.0] * 10 + [0.0] * 40)  # 40 h of zero: a dead meter, not a supply cut
    assert not supply_status(dead)["supply_off"].any()


def test_a_supply_on_column_is_trusted_over_inference():
    frame = _zone([50.0] * 8).assign(supply_on=[1, 1, 0, 0, 1, 1, 1, 1])
    status = supply_status(frame)
    assert status["supply_off"].tolist() == [False, False, True, True, False, False, False, False]


@pytest.fixture(scope="module")
def intermittent_scored():
    df = load_sensor_csv(config.SIM_INTERMITTENT_CSV)
    train, test = chronological_split(df, get_settings().dataset("intermittent").cutoff)
    return score_all_methods(train, test), test


def test_no_alarms_during_cuts_or_refills_and_cuts_are_not_dead_meters(intermittent_scored):
    scored, _ = intermittent_scored
    masked = scored["supply_off"] | scored["refill"]
    assert masked.sum() > 100
    for column in METHODS.values():
        assert scored.loc[masked, column].sum() == 0, column
    assert not scored["sensor_dead"].any()


def test_inferred_supply_matches_the_schedule(intermittent_scored):
    scored, test = intermittent_scored
    df = load_sensor_csv(config.SIM_INTERMITTENT_CSV).drop(columns="supply_on")
    train, test_no_col = chronological_split(df, get_settings().dataset("intermittent").cutoff)
    inferred = score_all_methods(train, test_no_col)
    assert (inferred["supply_off"].to_numpy() == scored["supply_off"].to_numpy()).mean() > 0.99


def test_refill_surges_do_not_flood_crews_with_false_alarms(intermittent_scored):
    """Regression gate for B2: with supply handling, every detector stays well under
    one false alarm per zone-week and beats random alarms with the same budget."""
    scored, _ = intermittent_scored
    table = compare_methods(scored).set_index("method")
    random_rate = table.filter(like="Random", axis=0)["false_alarms_per_zone_week"].iloc[0]
    for method in METHODS:
        assert table.loc[method, "false_alarms_per_zone_week"] < 1.0, method
        assert table.loc[method, "false_alarms_per_zone_week"] < random_rate, method
