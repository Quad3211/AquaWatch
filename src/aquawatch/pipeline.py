"""One scoring path for every detector, so all are compared on equal terms.

Owner: Nickel Small / Nicholas Smalling

Builds the deviation features once (static, rolling or learned-forecast expected-flow profile),
then fits and runs every detector in ``aquawatch.detectors.REGISTRY``.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from aquawatch.detectors import METHODS, Detector, build_detectors  # noqa: F401  (METHODS re-exported)
from aquawatch.model import (
    add_deviations,
    add_neighbour_features,
    add_persistence_features,
    add_rolling_deviations,
    build_zone_hour_profile,
)
from aquawatch.sensor_health import status_over_time
from aquawatch.settings import PROFILE_CHOICES, get_settings  # noqa: F401  (re-exported)
from aquawatch.supply import mask_supply_rows, supply_status


def build_features(
    train: pd.DataFrame, test: pd.DataFrame, profile_by: str | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Deviation features for train and test rows: expected flow/pressure, deviations
    and the 6 h / 24 h persistence features."""
    profile_by = profile_by or get_settings().profile.by
    if profile_by == "rolling":
        # Baseline = median of the previous weeks, updated as time moves on.
        train_f, test_f = add_rolling_deviations(train, test)
    elif profile_by == "forecast":
        # Learned normal: gradient-boosting forecast, label-free (aquawatch.forecast).
        from aquawatch.forecast import add_forecast_deviations

        train_f, test_f = add_forecast_deviations(train, test)
    else:
        profile = build_zone_hour_profile(train, by=profile_by)
        train_f, test_f = add_deviations(train, profile), add_deviations(test, profile)
    add_persistence_features(train_f, test_f)
    add_neighbour_features(train_f, test_f)
    return train_f, test_f


@dataclass
class Prepared:
    """Features for one train/later split, with supply and sensor-health status.

    ``train`` and ``later`` are deviation features. On masked rows (supply off
    or refilling) flow, pressure and deviations are blank (NaN), so detectors
    see nothing there; the raw readings are kept in ``_raw_flow`` and
    ``_raw_pressure`` for display. ``later`` also carries the status columns
    ``supply_off``, ``refill``, ``sensor_suspect`` and ``sensor_dead``.
    """

    train: pd.DataFrame
    later: pd.DataFrame
    healthy_train: pd.DataFrame
    no_alarm: pd.Series  # aligned to ``later``: dead sensor, supply off or refilling


@dataclass
class FittedDetectors:
    """Detectors fitted on the training window, ready to score any later window.

    ``prepare()`` still sees the later window for supply inference across the
    train/later boundary and for sensor-health status on later rows. Fitted
    parameters (profiles inside each detector, Isolation Forest trees, robust
    scales) come **only** from ``healthy_train`` and never from leak labels.
    """

    detectors: list[Detector]
    train: pd.DataFrame
    profile_by: str | None


def prepare(train: pd.DataFrame, later: pd.DataFrame, profile_by: str | None = None) -> Prepared:
    """Supply status, masking, deviation features and sensor health, shared by every evaluation.

    Note: ``supply_status`` runs on ``train`` concatenated with ``later``, so cut
    inference near the split can use a few hours of later context. Expected-flow
    profiles and detector ``fit`` use training rows only (see ``fit_detectors``).
    """
    supply = supply_status(pd.concat([train, later], ignore_index=True))
    split = len(train)

    def with_status(frame: pd.DataFrame, part: pd.DataFrame) -> pd.DataFrame:
        status = part.set_axis(frame.index)
        tagged = frame.assign(
            supply_off=status["supply_off"],
            refill=status["refill"],
            _raw_flow=frame["flow_index"],
            _raw_pressure=frame["pressure_index"],
        )
        return mask_supply_rows(tagged, status["supply_off"] | status["refill"])

    train_f, later_f = build_features(
        with_status(train, supply.iloc[:split]), with_status(later, supply.iloc[split:]), profile_by
    )
    for frame in (train_f, later_f):
        # Network-wide context: is any zone cut off or refilling at this hour?
        masked = frame["supply_off"] | frame["refill"]
        frame["network_supply_event"] = masked.groupby(frame["timestamp"]).transform("any")
    train_health, later_health = status_over_time(train_f, later_f)
    train_masked = train_f["supply_off"] | train_f["refill"]
    later_masked = later_f["supply_off"] | later_f["refill"]
    # Supply cuts are not sensor faults: blank readings there are expected.
    later_f["sensor_suspect"] = later_health["sensor_suspect"] & ~later_masked
    later_f["sensor_dead"] = later_health["sensor_dead"] & ~later_masked
    healthy_train = train_f[~(train_health["sensor_suspect"] & ~train_masked) & ~train_masked]
    return Prepared(train_f, later_f, healthy_train, later_f["sensor_dead"] | later_masked)


def restore_readings(frame: pd.DataFrame) -> pd.DataFrame:
    """Put the raw flow and pressure back (for tables and charts) and drop the helper columns."""
    out = frame.copy()
    out["flow_index"] = out.pop("_raw_flow")
    out["pressure_index"] = out.pop("_raw_pressure")
    return out


def fit_detectors(
    train: pd.DataFrame, test_for_prepare: pd.DataFrame, profile_by: str | None = None
) -> FittedDetectors:
    """Fit every registered detector on the training window (label-free).

    ``test_for_prepare`` is passed to ``prepare`` only so supply/sensor context
    across the split matches a full score run. Detectors ``fit`` on
    ``healthy_train`` only; leak labels are never used.
    """
    prepared = prepare(train, test_for_prepare, profile_by)
    detectors: list[Detector] = []
    for detector in build_detectors():
        detector.fit(prepared.healthy_train)
        detectors.append(detector)
    return FittedDetectors(detectors=detectors, train=train, profile_by=profile_by)


def score_with(fitted: FittedDetectors, test: pd.DataFrame) -> pd.DataFrame:
    """Score a later window with already-fitted detectors (no re-training)."""
    prepared = prepare(fitted.train, test, fitted.profile_by)
    scored = prepared.later
    for detector in fitted.detectors:
        scored[f"{detector.column}_score"] = detector.score(scored)
        scored[detector.column] = detector.alarms(scored).where(~prepared.no_alarm, 0).astype(int)
    return restore_readings(scored)


def score_all_methods(train: pd.DataFrame, test: pd.DataFrame, profile_by: str | None = None) -> pd.DataFrame:
    """Fit every registered detector on the training window (no labels) and add its
    alarms (``<column>``) and scores (``<column>_score``) to the test rows.

    Thin wrapper around ``fit_detectors`` + ``score_with`` so existing callers and
    golden results stay unchanged.

    - Sensor health (``aquawatch.sensor_health``): suspect readings are left out
      of training, and dead readings (zero flow or no baseline) never alarm.
      Non-zero flat-lines still alarm, so a real leak on a coarse meter is not
      hidden.
    - Intermittent supply (``aquawatch.supply``): hours with supply off and the
      refill hours after it are left out of the baseline and training and never
      alarm, so a refill surge is not mistaken for a burst.
    """
    return score_with(fit_detectors(train, test, profile_by), test)
