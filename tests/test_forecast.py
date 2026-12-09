"""Tests for the learned forecast profile (src/aquawatch/forecast.py)."""

from __future__ import annotations

import pandas as pd
import pytest

from aquawatch import config
from aquawatch.data_loader import chronological_split, load_sensor_csv
from aquawatch.detectors import LABEL_COLUMNS
from aquawatch.forecast import add_forecast_deviations
from aquawatch.pipeline import score_all_methods
from aquawatch.settings import get_settings


@pytest.fixture(scope="module")
def split():
    frame = load_sensor_csv(config.SIM_CSV)
    return chronological_split(frame, get_settings().dataset("simulated").cutoff)


@pytest.fixture(scope="module")
def forecast(split):
    train, test = split
    return add_forecast_deviations(train, test)


def test_outputs_match_the_other_profiles(forecast, split):
    hist, later = forecast
    _, test = split
    assert len(later) == len(test)
    for col in ("expected_flow", "expected_pressure", "flow_rel_dev", "pressure_dev"):
        assert col in later.columns and later[col].notna().mean() > 0.95
    assert (later["expected_flow"] > 0).all()
    assert not {"_ratio", "_offset"} & set(later.columns)


def test_training_never_reads_labels(split, forecast):
    train, test = split
    stripped = add_forecast_deviations(
        train.drop(columns=list(LABEL_COLUMNS)), test.drop(columns=list(LABEL_COLUMNS))
    )
    pd.testing.assert_series_equal(stripped[1]["expected_flow"], forecast[1]["expected_flow"])


def test_a_leak_cannot_hide_inside_its_own_forecast(split, forecast):
    """The zone's own flow is never an input, so a leak cannot become 'the new normal'."""
    train, test = split
    zone = sorted(test["zone"].unique())[0]
    leaky = test.copy()
    window = (leaky["zone"] == zone) & (leaky["timestamp"] >= leaky["timestamp"].min() + pd.Timedelta(days=5))
    leaky.loc[window, "flow_index"] *= 1.3
    _, with_leak = add_forecast_deviations(train, leaky)
    mine = with_leak["zone"] == zone
    pd.testing.assert_series_equal(
        with_leak.loc[mine, "expected_flow"], forecast[1].loc[mine, "expected_flow"]
    )
    assert (with_leak.loc[mine, "flow_rel_dev"] > forecast[1].loc[mine, "flow_rel_dev"]).sum() > 0


def test_no_peeking_at_later_hours(split, forecast):
    train, test = split
    half = test[test["timestamp"] < test["timestamp"].min() + pd.Timedelta(days=20)]
    _, early = add_forecast_deviations(train, half)
    keys = ["zone", "timestamp"]
    both = early[[*keys, "expected_flow"]].merge(
        forecast[1][[*keys, "expected_flow"]], on=keys, suffixes=("_early", "_full")
    )
    assert len(both) == len(early)  # rows are ordered zone by zone, so match on keys
    pd.testing.assert_series_equal(both["expected_flow_early"], both["expected_flow_full"], check_names=False)


def test_one_meter_without_neighbours_works(split):
    train, test = split
    zone = sorted(train["zone"].unique())[0]
    _, later = add_forecast_deviations(train[train["zone"] == zone], test[test["zone"] == zone])
    assert later["expected_flow"].notna().all()


def test_every_detector_runs_on_the_forecast_profile():
    train, test = chronological_split(load_sensor_csv(config.DEMO_CSV), get_settings().dataset("demo").cutoff)
    scored = score_all_methods(train, test, profile_by="forecast")
    assert {"ai_pred", "fp_rule_pred"} <= set(scored.columns)
    assert len(scored) == len(test)
