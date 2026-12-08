"""What-if leak injection for the live demo (guide before-and-after)."""

from __future__ import annotations

import re

import pandas as pd
import pytest

from aquawatch.data_loader import chronological_split, load_sensor_csv
from aquawatch.detectors import METHODS
from aquawatch.pipeline import fit_detectors, score_with
from aquawatch.settings import get_settings
from aquawatch.whatif import compare_inject, inject_leak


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
    scored_before = score_with(fitted_det, test)
    start = test["timestamp"].min() + pd.Timedelta(days=1)
    injected = inject_leak(test, zone="Zone 02", start=start, hours=12, pct=15)
    _ = score_with(fitted_det, injected)  # scoring an injected copy must not move the fitted state
    pd.testing.assert_frame_equal(train, train_before)
    pd.testing.assert_frame_equal(score_with(fitted_det, test), scored_before)


def _frame(flags: list[int], zone: str = "Zone 01") -> pd.DataFrame:
    times = pd.date_range("2026-08-01", periods=len(flags), freq="h")
    return pd.DataFrame({"zone": zone, "timestamp": times, "ai_pred": flags})


def test_compare_inject_never_credits_alarms_that_were_already_there():
    before = _frame([0, 1, 1, 0, 0, 0])
    after = _frame([0, 1, 1, 0, 0, 0])
    result = compare_inject(
        before, after, zone="Zone 01", start="2026-08-01 00:00", hours=6, column="ai_pred"
    )
    assert result.before_alarm_hours == 2
    assert result.new_alarm_hours == 0
    assert not result.flagged
    assert result.hours_to_first_new is None


def test_compare_inject_counts_new_alarms_and_time_from_leak_start():
    before = _frame([0, 1, 0, 0, 0, 0])
    after = _frame([0, 1, 0, 1, 1, 0])
    result = compare_inject(
        before, after, zone="Zone 01", start="2026-08-01 00:00", hours=6, column="ai_pred"
    )
    assert result.flagged
    assert result.new_alarm_hours == 2
    assert result.hours_to_first_new == 3


def test_compare_inject_window_is_exactly_hours_long():
    # An alarm in the hour right after the window must not count.
    before = _frame([0, 0, 0, 0])
    after = _frame([0, 0, 0, 1])
    result = compare_inject(
        before, after, zone="Zone 01", start="2026-08-01 00:00", hours=3, column="ai_pred"
    )
    assert not result.flagged


def test_demo_check_looks_for_what_the_app_actually_shows():
    """The safety check must click the real button and look for the real answers."""
    from aquawatch import config
    from aquawatch.demo import BUILTIN
    from aquawatch.demo_check import INJECT_ANSWERS, INJECT_LABEL

    app = (config.PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
    assert re.search(r'\.button\(\s*"' + re.escape(INJECT_LABEL) + '"', app), "Inject button label changed"
    for answer in INJECT_ANSWERS:
        assert f"**{answer}**" in app
    # demo_check switches datasets via sidebar_label; app.DATASETS must use the same keys.
    for info in BUILTIN.values():
        assert '["sidebar_label"]' in app or info["sidebar_label"] in app
        assert "sidebar_label" in info
