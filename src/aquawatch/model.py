"""Zone/hour profiling and Isolation Forest detection.

Owner: Nickel Small
"""

from __future__ import annotations

import hashlib
import json
import warnings
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import sklearn
import skops
import skops.io as sio
from sklearn.ensemble import IsolationForest

from aquawatch import config
from aquawatch.errors import DataError
from aquawatch.settings import get_settings

FEATURE_COLS = ["flow_rel_dev", "pressure_dev"]


# How the "expected" flow and pressure are looked up. Demand differs by day of
# week, so a profile keyed only on hour of day mistakes every weekend morning
# for a leak. "day_type" (weekday/weekend) needs few weeks of history;
# "hour_of_week" is finer but needs several weeks per cell.
PROFILE_KEYS = {
    "hour": ["zone", "hour"],
    "day_type": ["zone", "day_type", "hour"],
    "hour_of_week": ["zone", "day_of_week", "hour"],
}
PROFILE_VALUE_COLS = ["expected_flow", "expected_pressure"]


def add_calendar_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Add ``day_of_week`` (0 = Monday) and ``day_type`` (weekday/weekend)."""
    out = frame.copy()
    out["day_of_week"] = out["timestamp"].dt.dayofweek.astype(int)
    out["day_type"] = out["day_of_week"].map(lambda d: "weekend" if d >= 5 else "weekday")
    return out


def profile_keys(profile: pd.DataFrame) -> list[str]:
    """The lookup columns a saved profile was built with."""
    return [c for c in profile.columns if c not in PROFILE_VALUE_COLS]


def build_zone_hour_profile(train: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    """Typical flow/pressure per zone and hour (and day type, by default).

    Uses the median of *all* training rows, so no labels are needed. The median
    is robust: a few leak hours in the training window barely move it, unlike
    the mean. ``by`` is a key of ``PROFILE_KEYS`` (default ``get_settings().profile.by``).
    """
    if train.empty:
        raise DataError("No training rows are available.")
    by = by or get_settings().profile.by
    if by not in PROFILE_KEYS:
        raise DataError(f"Unknown profile type {by!r}; choose from {sorted(PROFILE_KEYS)}.")
    return (
        add_calendar_columns(train)
        .groupby(PROFILE_KEYS[by])
        .agg(
            expected_flow=("flow_index", "median"),
            expected_pressure=("pressure_index", "median"),
        )
        .reset_index()
    )


def relative_deviation(observed: pd.Series, expected: pd.Series) -> pd.Series:
    """(observed - expected) / expected, or NaN ("unknown") where expected flow is not positive.

    A zone whose usual flow is zero (dead meter, supply cut) has no meaningful
    relative deviation; NaN marks it so sensor-health checks can flag it
    instead of producing infinite or 0/0 values that look like leaks.
    """
    usable = expected.where(expected > 0)
    return (observed - usable) / usable


def add_rolling_deviations(
    history: pd.DataFrame, frame: pd.DataFrame, days: int | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Deviation features against a *rolling* baseline (profile ``"rolling"``).

    Expected flow/pressure for each zone, day type and hour is the median of
    the same slot over the previous ``days`` days, using past data only. The
    baseline follows slow drift (seasons, leaks that are known and accepted),
    so detectors respond to *new* changes. A static profile learned once
    instead flags every hour after demand or background leakage shifts.

    Returns (history_features, frame_features). History rows without a full
    window behind them are dropped.
    """
    days = days or get_settings().profile.rolling_days
    both = add_calendar_columns(
        pd.concat([history.assign(_part="history"), frame.assign(_part="frame")], ignore_index=True)
    ).sort_values(["zone", "day_type", "hour", "timestamp"])
    window = f"{days}D"
    for value, expected in (("flow_index", "expected_flow"), ("pressure_index", "expected_pressure")):
        rolled = (
            both.groupby(["zone", "day_type", "hour"], sort=False)
            .rolling(window, on="timestamp", closed="left", min_periods=3)[value]
            .median()
        )
        # ``both`` is sorted by the group keys then time, which is exactly the
        # order the grouped rolling result comes back in, so assign by position.
        both[expected] = rolled.to_numpy()
    both = both.sort_values(["zone", "timestamp"])
    both["flow_rel_dev"] = relative_deviation(both["flow_index"], both["expected_flow"])
    both["pressure_dev"] = both["pressure_index"] - both["expected_pressure"]
    hist = both[(both["_part"] == "history") & both["expected_flow"].notna()].drop(columns="_part")
    out = both[both["_part"] == "frame"].drop(columns="_part")
    if out["expected_flow"].isna().any():
        raise DataError("Not enough history before the test window for the rolling profile.")
    return hist.reset_index(drop=True), out.reset_index(drop=True)


def select_typical_rows(features: pd.DataFrame, z_cutoff: float | None = None) -> pd.DataFrame:
    """Drop training rows that already look abnormal, without using labels.

    For each zone, a robust z-score (median/MAD) is computed for both deviation
    features. Rows beyond ``z_cutoff`` on either feature are left out of the
    Isolation Forest's training set, so past leaks in the history do not teach
    the model that leaks are normal.
    """
    cutoff = get_settings().isolation_forest.robust_z_cutoff if z_cutoff is None else z_cutoff
    keep = pd.Series(True, index=features.index)
    for col in FEATURE_COLS:
        grouped = features.groupby("zone")[col]
        median = grouped.transform("median")
        mad = grouped.transform(lambda x: (x - x.median()).abs().median())
        # 0.6745 scales MAD to match a standard deviation for normal data.
        robust_z = 0.6745 * (features[col] - median) / mad.replace(0, float("nan"))
        keep &= robust_z.abs().fillna(0) <= cutoff
        keep &= features[col].notna()  # rows with an unknown deviation are never "typical"
    if "network_supply_event" in features.columns:
        # Hours when some zone on the shared network is cut off or refilling shift
        # pressure everywhere. They are normal operation, not leaks, so keep them
        # even though they look unusual; otherwise the model never learns them.
        complete = features[FEATURE_COLS].notna().all(axis=1)
        keep |= features["network_supply_event"].astype(bool) & complete
    typical = features[keep]
    if typical.empty:
        raise DataError("Robust filter removed every training row; check the data.")
    return typical


def add_deviations(frame: pd.DataFrame, profile: pd.DataFrame) -> pd.DataFrame:
    """Attach expected values and deviation features used by rule + AI."""
    keys = profile_keys(profile)
    out = add_calendar_columns(frame).merge(profile, on=keys, how="left")
    if out[PROFILE_VALUE_COLS].isna().any().any():
        raise DataError(
            f"Some {'/'.join(keys)} combinations have no training reference profile; "
            "the training window may be too short for this profile type."
        )
    out["flow_rel_dev"] = relative_deviation(out["flow_index"], out["expected_flow"])
    out["pressure_dev"] = out["pressure_index"] - out["expected_pressure"]
    return out


PERSISTENCE_COLS = ["flow_dev_6h", "flow_dev_24h"]
NEIGHBOUR_COLS = ["neighbour_flow_rel_dev"]


def add_neighbour_features(*frames: pd.DataFrame) -> None:
    """Mean flow deviation of *other* zones at the same timestamp (label-free).

    Shared-network pressure/flow effects show up as neighbours moving together.
    Computed per frame in place; needs ``timestamp``, ``zone``, ``flow_rel_dev``.
    """
    for frame in frames:
        if frame.empty or "flow_rel_dev" not in frame.columns:
            for col in NEIGHBOUR_COLS:
                if col not in frame.columns:
                    frame[col] = pd.NA
            continue
        totals = frame.groupby("timestamp", sort=False)["flow_rel_dev"].transform("sum")
        counts = frame.groupby("timestamp", sort=False)["flow_rel_dev"].transform("count")
        # Exclude this zone: (sum - self) / (n - 1). Alone at an hour → 0 (no peers).
        other_n = counts - 1
        neighbour = (totals - frame["flow_rel_dev"]) / other_n.where(other_n > 0)
        frame["neighbour_flow_rel_dev"] = neighbour.where(other_n > 0, 0.0)


def add_persistence_features(history: pd.DataFrame, frame: pd.DataFrame) -> None:
    """Add 6-hour and 24-hour trailing means of the flow deviation, in place.

    A leak is a lasting shift; one unusual hour is often noise. These features
    let a detector see how long flow has been high. Computed over history and
    frame together (past values only) so the first test hours have a full
    window; blank (masked) hours are skipped.
    """
    both = pd.concat(
        [history[["zone", "timestamp", "flow_rel_dev"]], frame[["zone", "timestamp", "flow_rel_dev"]]],
        keys=["history", "frame"],
    ).reset_index(level=0, names="_part")
    both = both.reset_index(names="_row").sort_values(["zone", "timestamp"])
    grouped = both.groupby("zone")["flow_rel_dev"]
    both["flow_dev_6h"] = grouped.transform(lambda s: s.rolling(6, min_periods=3).mean())
    both["flow_dev_24h"] = grouped.transform(lambda s: s.rolling(24, min_periods=6).mean())
    for part, target in (("history", history), ("frame", frame)):
        values = both[both["_part"] == part].set_index("_row")
        for col in PERSISTENCE_COLS:
            target[col] = values[col].reindex(target.index)


def train_isolation_forest(
    train_features: pd.DataFrame,
    *,
    n_estimators: int | None = None,
    contamination: float | None = None,
    random_state: int | None = None,
    features: list[str] | tuple[str, ...] | None = None,
) -> IsolationForest:
    """Fit Isolation Forest on normal deviation features only (no labels).

    ``features`` defaults to flow and pressure deviation (``FEATURE_COLS``).
    """
    cfg = get_settings().isolation_forest
    model = IsolationForest(
        n_estimators=n_estimators if n_estimators is not None else cfg.n_estimators,
        contamination=contamination if contamination is not None else cfg.contamination,
        random_state=random_state if random_state is not None else cfg.random_state,
    )
    model.fit(train_features[list(features or FEATURE_COLS)])
    return model


def predict_isolation_forest(model: IsolationForest, frame: pd.DataFrame) -> pd.Series:
    """Return 1 for anomaly (-1 from sklearn), else 0."""
    preds = model.predict(frame[FEATURE_COLS])
    return pd.Series((preds == -1).astype(int), index=frame.index, name="ai_pred")


# The only non-default type an Isolation Forest needs when loading with skops.
# Listing it explicitly means a tampered file containing anything else is refused.
TRUSTED_SKOPS_TYPES = ["sklearn.tree._tree.Tree"]


def data_fingerprint(frame: pd.DataFrame) -> str:
    """Short SHA-256 of the training data, so a saved model can be traced to it."""
    digest = hashlib.sha256(pd.util.hash_pandas_object(frame, index=False).values.tobytes())
    return digest.hexdigest()[:16]


def save_model_artifacts(
    model: IsolationForest,
    profile: pd.DataFrame,
    *,
    train: pd.DataFrame | None = None,
    model_path: Path | None = None,
    profile_path: Path | None = None,
    metadata_path: Path | None = None,
) -> tuple[Path, Path, Path]:
    """Save model (skops, not pickle), profile and a metadata JSON.

    Pickle/joblib files can run arbitrary code when loaded and break across
    library versions, so the model is stored with skops and never committed.
    """
    model_path = model_path or config.MODEL_PATH
    profile_path = profile_path or config.PROFILE_PATH
    metadata_path = metadata_path or config.MODEL_METADATA_PATH
    model_path.parent.mkdir(parents=True, exist_ok=True)
    sio.dump(model, model_path)
    profile.to_csv(profile_path, index=False)
    metadata = {
        "created_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "model_file": model_path.name,
        "profile_file": profile_path.name,
        "features": FEATURE_COLS,
        "params": model.get_params(),
        "robust_z_cutoff": get_settings().isolation_forest.robust_z_cutoff,
        "settings_fingerprint": get_settings().fingerprint(),
        "profile_keys": profile_keys(profile),
        "train_cutoff": get_settings().dataset("demo").cutoff,
        "train_rows": None if train is None else len(train),
        "train_data_sha256_16": None if train is None else data_fingerprint(train),
        "sklearn_version": sklearn.__version__,
        "skops_version": skops.__version__,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, default=str))
    return model_path, profile_path, metadata_path


def load_model_artifacts(
    *,
    model_path: Path | None = None,
    profile_path: Path | None = None,
    metadata_path: Path | None = None,
) -> tuple[IsolationForest, pd.DataFrame]:
    """Load a saved model + profile, warning if scikit-learn has changed since saving."""
    model_path = model_path or config.MODEL_PATH
    profile_path = profile_path or config.PROFILE_PATH
    metadata_path = metadata_path or config.MODEL_METADATA_PATH
    if not model_path.exists() or not profile_path.exists():
        raise FileNotFoundError(
            f"Saved artifacts not found. Run: aquawatch train (looked for {model_path} and {profile_path})"
        )
    if metadata_path.exists():
        saved_with = json.loads(metadata_path.read_text()).get("sklearn_version")
        if saved_with and saved_with != sklearn.__version__:
            warnings.warn(
                f"Model was saved with scikit-learn {saved_with} but {sklearn.__version__} "
                "is installed; retrain with `aquawatch train`.",
                stacklevel=2,
            )
    model = sio.load(model_path, trusted=TRUSTED_SKOPS_TYPES)
    profile = pd.read_csv(profile_path)
    return model, profile


def fit_detector(train: pd.DataFrame, profile_by: str | None = None) -> tuple[IsolationForest, pd.DataFrame]:
    """Build the zone/hour profile and fit Isolation Forest on the training window.

    Never reads ``simulated_leak_label`` or ``simulated_event_id``: a real utility
    has no such labels, so training must work without them.
    """
    from aquawatch.sensor_health import suspect_readings

    profile = build_zone_hour_profile(train, by=profile_by)
    features = add_deviations(train, profile)
    # Same training rows as the pipeline: no suspected sensor faults (aquawatch.sensor_health).
    train_features = select_typical_rows(features[~suspect_readings(features)])
    model = train_isolation_forest(train_features)
    return model, profile


def run_detection(
    train: pd.DataFrame, test: pd.DataFrame, profile_by: str | None = None
) -> tuple[pd.DataFrame, IsolationForest]:
    """Full Phase 1 detection path on a chronological split (label-free training)."""
    model, profile = fit_detector(train, profile_by=profile_by)
    test_features = add_deviations(test, profile)
    test_features["ai_pred"] = predict_isolation_forest(model, test_features)
    return test_features, model
