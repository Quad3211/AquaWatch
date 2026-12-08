"""Learned forecast of "normal" flow and pressure (profile ``"forecast"``).

The other profiles say "normal is the median of this zone at this hour". The
forecast profile learns normal with a gradient-boosting model
(scikit-learn ``HistGradientBoostingRegressor``) so it can also follow things a
fixed median cannot:

* **shared demand** across the network (hot days, holidays): the median, over
  the *other* zones at the same hour, of how far their flow is above their own
  median profile;
* **shared pressure** changes on the mains (the same idea for pressure);
* **season** (day of year), but only when the training window covers most of a
  year, because trees cannot extrapolate a season they never saw.

What it deliberately does **not** use: the zone's own recent flow. A model that
sees last week's flow learns a lasting leak as the new normal and hides it.
Because of that, a leak in one zone cannot change that zone's own forecast
(``tests/test_forecast.py`` checks this).

Training is label-free, like every detector: the leak labels are never read.
Rows are the training window's readings minus supply-masked hours and minus
rows that already look unusual (the same robust filter Isolation Forest uses).
Deviations for the training window come from **out-of-fold** predictions over
contiguous time blocks, so detectors are calibrated on honest errors, not on
the model's fit to its own training data. Model settings are fixed in advance
(``FORECAST_PARAMS``), not tuned on any test window.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from aquawatch.errors import DataError
from aquawatch.model import (
    FEATURE_COLS,
    add_deviations,
    build_zone_hour_profile,
    relative_deviation,
    select_typical_rows,
)

# Fixed in advance (moderate, regularised defaults); not tuned on any test window.
FORECAST_PARAMS = {
    "max_iter": 200,
    "learning_rate": 0.05,
    "max_leaf_nodes": 15,
    "min_samples_leaf": 50,
    "l2_regularization": 1.0,
    "random_state": 0,
}
OUT_OF_FOLD_BLOCKS = 4
SEASON_MIN_DAYS = 330  # use day-of-year only when training covers most of a year
MIN_TRAIN_ROWS = 200
RATIO_FLOOR = 0.05


def _other_zone_median(frame: pd.DataFrame, col: str) -> pd.Series:
    """For each row: median of ``col`` over the *other* zones at the same timestamp (NaN if none)."""
    wide = frame.pivot_table(index="timestamp", columns="zone", values=col, aggfunc="mean", dropna=False)
    others = pd.DataFrame(index=wide.index)
    for zone in wide.columns:
        rest = wide.drop(columns=zone)
        others[zone] = rest.median(axis=1, skipna=True) if not rest.empty else np.nan
    stacked = others.stack(future_stack=True).rename("value").reset_index()
    stacked.columns = ["timestamp", "zone", "value"]
    keyed = frame[["timestamp", "zone"]].merge(stacked, on=["timestamp", "zone"], how="left")
    return pd.Series(keyed["value"].to_numpy(), index=frame.index)


def _design(frame: pd.DataFrame, zones: list[str], use_season: bool) -> pd.DataFrame:
    """Model inputs. Never contains the zone's own flow or pressure."""
    x = pd.DataFrame(index=frame.index)
    x["zone_code"] = frame["zone"].map({z: i for i, z in enumerate(zones)}).astype(float)
    x["hour"] = frame["timestamp"].dt.hour
    x["day_of_week"] = frame["timestamp"].dt.dayofweek
    if use_season:
        doy = frame["timestamp"].dt.dayofyear
        x["season_sin"] = np.sin(2 * np.pi * doy / 365.25)
        x["season_cos"] = np.cos(2 * np.pi * doy / 365.25)
    if len(zones) > 1:  # with one meter there are no other zones to learn shared demand from
        x["network_flow_ratio"] = _other_zone_median(frame, "_ratio")
        x["network_pressure_offset"] = _other_zone_median(frame, "_offset")
    return x


def _model() -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(categorical_features=[0], **FORECAST_PARAMS)


def _fit_predict(x_fit: pd.DataFrame, y_fit: pd.Series, x_pred: pd.DataFrame, fallback: float) -> np.ndarray:
    if len(x_fit) < MIN_TRAIN_ROWS:
        return np.full(len(x_pred), fallback)
    return _model().fit(x_fit, y_fit).predict(x_pred)


def add_forecast_deviations(history: pd.DataFrame, frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Deviation features against a learned forecast of normal flow and pressure.

    Returns (history_features, frame_features) with the same columns as
    ``add_deviations``: ``expected_flow``, ``expected_pressure``,
    ``flow_rel_dev`` and ``pressure_dev``.
    """
    if history.empty:
        raise DataError("No training rows are available.")
    base = build_zone_hour_profile(history, by="day_type")
    hist = add_deviations(history, base)
    later = add_deviations(frame, base)
    zones = sorted(set(hist["zone"]) | set(later["zone"]))
    span_days = (history["timestamp"].max() - history["timestamp"].min()).days
    use_season = span_days >= SEASON_MIN_DAYS

    for part in (hist, later):
        part["_ratio"] = part["flow_index"] / part["expected_flow"].where(part["expected_flow"] > 0)
        part["_offset"] = part["pressure_index"] - part["expected_pressure"]
    # Network context uses only the same hour, so it is available in real time.
    x_hist = _design(hist, zones, use_season)
    x_later = _design(later, zones, use_season)

    typical_index = select_typical_rows(hist.dropna(subset=FEATURE_COLS)).index
    usable = hist.index.isin(typical_index) & hist["_ratio"].notna() & hist["_offset"].notna()

    targets = {"_ratio": 1.0, "_offset": 0.0}
    hist_pred = {name: np.full(len(hist), fallback) for name, fallback in targets.items()}
    # Out-of-fold predictions for the training window, in contiguous time blocks.
    times = hist["timestamp"]
    edges = times.quantile(np.linspace(0, 1, OUT_OF_FOLD_BLOCKS + 1)).to_numpy()
    for b in range(OUT_OF_FOLD_BLOCKS):
        in_block = (times >= edges[b]) & ((times < edges[b + 1]) if b < OUT_OF_FOLD_BLOCKS - 1 else True)
        in_block = np.asarray(in_block, dtype=bool)
        fit_rows = usable & ~in_block
        for name, fallback in targets.items():
            hist_pred[name][in_block] = _fit_predict(
                x_hist[fit_rows], hist.loc[fit_rows, name], x_hist[in_block], fallback
            )
    later_pred = {
        name: _fit_predict(x_hist[usable], hist.loc[usable, name], x_later, fallback)
        for name, fallback in targets.items()
    }

    for part, pred in ((hist, hist_pred), (later, later_pred)):
        part["expected_flow"] = part["expected_flow"] * np.clip(pred["_ratio"], RATIO_FLOOR, None)
        part["expected_pressure"] = part["expected_pressure"] + pred["_offset"]
        part["flow_rel_dev"] = relative_deviation(part["flow_index"], part["expected_flow"])
        part["pressure_dev"] = part["pressure_index"] - part["expected_pressure"]
        part.drop(columns=["_ratio", "_offset"], inplace=True)
    return hist.reset_index(drop=True), later.reset_index(drop=True)


__all__ = ["FORECAST_PARAMS", "add_forecast_deviations"]
