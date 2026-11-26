"""What-if leak injection for the live demo (guide before-and-after)."""

from __future__ import annotations

import pandas as pd
import pytest

from aquawatch.data_loader import chronological_split, load_sensor_csv
from aquawatch.detectors import METHODS
from aquawatch.pipeline import fit_detectors, score_with
from aquawatch.settings import get_settings
from aquawatch.whatif import inject_leak


@pytest.fixture(scope="module")
def sim_split():
    from aquawatch import config

    cutoff = str(get_settings().dataset("simulated").cutoff)
    return chronological_split(load_sensor_csv(config.SIM_CSV), cutoff)


@pytest.fixture(scope="module")
def fitted(sim_split):
    train, test = sim_split
    return fit_detectors(train, test), train, test


def test_inject_does_not_mutate_input(fitted):
    _fitted, _train, test = fitted
    before = test.copy(deep=True)
    _ = inject_leak(test, zone="Zone 01", start=test["timestamp"].min(), hours=24, pct=10)
    pd.testing.assert_frame_equal(test, before)


def test_large_leak_flagged_by_flow_pressure_rule(fitted):
    fitted_det, _train, test = fitted
    start = test["timestamp"].min() + pd.Timedelta(days=2)
    zone = "Zone 01"
    injected = inject_leak(test, zone=zone, start=start, hours=24, pct=30, pressure_drop=True)
    scored = score_with(fitted_det, injected)
    window = scored[
        (scored["zone"] == zone) & scored["timestamp"].between(start, start + pd.Timedelta(hours=23))
    ]
    col = METHODS["Flow + pressure rule"]
    assert int(window[col].sum()) > 0


def test_tiny_leak_usually_not_flagged(fitted):
    """Honest limit: ~1% of mean inflow is usually invisible to the flow+pressure rule."""
    fitted_det, _train, test = fitted
    start = test["timestamp"].min() + pd.Timedelta(days=2)
    zone = "Zone 01"
    injected = inject_leak(test, zone=zone, start=start, hours=24, pct=1, pressure_drop=True)
    scored = score_with(fitted_det, injected)
    window = scored[
        (scored["zone"] == zone) & scored["timestamp"].between(start, start + pd.Timedelta(hours=23))
    ]
    col = METHODS["Flow + pressure rule"]
    assert int(window[col].sum()) == 0


def test_injection_does_not_change_training_or_fit(fitted):
    fitted_det, train, test = fitted
    train_before = train.copy(deep=True)
    start = test["timestamp"].min() + pd.Timedelta(days=1)
    _ = inject_leak(test, zone="Zone 02", start=start, hours=12, pct=15)
    pd.testing.assert_frame_equal(train, train_before)
    # Re-scoring the original test with the same fitted object still works.
    scored = score_with(fitted_det, test)
    assert METHODS["Isolation Forest"] in scored.columns
