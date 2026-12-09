"""Inject a synthetic leak into a held-out window for the live demo (guide §18.1).

Changes only a **copy** of the test window. Never touches training data. Leak
labels may be set so the result can be scored; detectors never train on them.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

# Pressure drop as a share of the hour's measured pressure, scaled by leak size.
# Orifice-style leaks pull more flow as pressure stays up; here we approximate
# the observed pressure fall as ``PRESSURE_DROP_SCALE * leak_fraction`` of the
# current reading (capped so pressure stays non-negative). Not a hydraulic
# calibration — stated in the UI.
PRESSURE_DROP_SCALE = 0.40
INJECTED_EVENT_ID = "whatif-inject"


def inject_leak(
    test_df: pd.DataFrame,
    *,
    zone: str,
    start: pd.Timestamp | str,
    hours: int,
    pct: float,
    pressure_drop: bool = True,
) -> pd.DataFrame:
    """Return a copy of ``test_df`` with extra flow (and optional pressure drop) in one zone.

    ``pct`` is leak size as a percent of that zone's mean inflow over the whole
    window (for example 10 means +10% of mean flow for ``hours`` hours from
    ``start``). Labels are set only on the injected hours so metrics can score
    the what-if; they are never used for fitting.
    """
    if hours < 1:
        raise ValueError("hours must be at least 1")
    if pct <= 0:
        raise ValueError("pct must be positive")

    out = test_df.copy()
    start_ts = pd.Timestamp(start)
    end_ts = start_ts + pd.Timedelta(hours=hours - 1)
    zone_mask = out["zone"] == zone
    if not zone_mask.any():
        raise ValueError(f"Unknown zone: {zone}")

    mean_flow = float(out.loc[zone_mask, "flow_index"].mean())
    extra = mean_flow * (pct / 100.0)
    window = zone_mask & out["timestamp"].between(start_ts, end_ts)
    if not window.any():
        raise ValueError(f"No readings for {zone} between {start_ts} and {end_ts} in this window")

    out.loc[window, "flow_index"] = out.loc[window, "flow_index"] + extra
    if pressure_drop:
        drop_frac = min(0.95, (pct / 100.0) * PRESSURE_DROP_SCALE)
        out.loc[window, "pressure_index"] = (out.loc[window, "pressure_index"] * (1.0 - drop_frac)).clip(
            lower=0.0
        )

    if "simulated_leak_label" in out.columns:
        out.loc[window, "simulated_leak_label"] = 1
    if "simulated_event_id" in out.columns:
        # Clear any overlapping prior labels in this zone/window so the inject is one event.
        out.loc[window, "simulated_event_id"] = INJECTED_EVENT_ID

    return out


@dataclass(frozen=True)
class InjectResult:
    """What one detector did in the injected window, before vs after the change.

    Only alarm hours that are **new** after the injection count as the detector
    reacting to it, so an alarm that was already there (a simulated leak or a
    false alarm) is never credited to the injected leak.
    """

    before_alarm_hours: int
    after_alarm_hours: int
    new_alarm_hours: int
    first_new_alarm: pd.Timestamp | None
    hours_to_first_new: float | None

    @property
    def flagged(self) -> bool:
        return self.new_alarm_hours > 0


def compare_inject(
    before: pd.DataFrame,
    after: pd.DataFrame,
    *,
    zone: str,
    start: pd.Timestamp | str,
    hours: int,
    column: str,
) -> InjectResult:
    """Compare one detector's alarms in ``[start, start + hours - 1]`` for ``zone``."""
    start_ts = pd.Timestamp(start)
    end_ts = start_ts + pd.Timedelta(hours=hours - 1)

    def window(frame: pd.DataFrame) -> pd.Series:
        rows = frame[(frame["zone"] == zone) & frame["timestamp"].between(start_ts, end_ts)]
        return rows.set_index("timestamp")[column].astype(int)

    was, now = window(before), window(after)
    was = was.reindex(now.index, fill_value=0)
    new = now[(now == 1) & (was == 0)]
    first = new.index.min() if len(new) else None
    return InjectResult(
        before_alarm_hours=int(was.sum()),
        after_alarm_hours=int(now.sum()),
        new_alarm_hours=len(new),
        first_new_alarm=first,
        hours_to_first_new=(first - start_ts) / pd.Timedelta(hours=1) if first is not None else None,
    )


__all__ = ["INJECTED_EVENT_ID", "PRESSURE_DROP_SCALE", "InjectResult", "compare_inject", "inject_leak"]
