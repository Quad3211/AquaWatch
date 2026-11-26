"""AquaWatch Jamaica: Streamlit test product.

Owners: Jason Williams (layout) / Romaro Dixion (charts & demo controls)

Run:
    python -m streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from aquawatch import config
from aquawatch.alerts import build_alert_table, build_event_alerts
from aquawatch.data_loader import (
    chronological_split,
    load_sensor_csv,
    load_uploaded_csv,
    midpoint_cutoff,
)
from aquawatch.demo import BUILTIN, file_sha256, load_precomputed
from aquawatch.metrics import (
    METHODS,
    ai_vs_rule_verdict,
    compare_methods,
    detection_by_leak_size,
    event_scores,
    format_comparison,
    true_events,
)
from aquawatch.pipeline import FittedDetectors, fit_detectors, score_all_methods, score_with
from aquawatch.schema import find_gaps
from aquawatch.settings import get_settings
from aquawatch.whatif import PRESSURE_DROP_SCALE, inject_leak

cfg = get_settings()

UPLOAD = "Upload a CSV"
# Label -> meta (dataset_key maps to aquawatch.demo.BUILTIN for precompute).
DATASETS = {
    BUILTIN["simulated"]["label"]: {**BUILTIN["simulated"], "dataset_key": "simulated"},
    BUILTIN["intermittent"]["label"]: {**BUILTIN["intermittent"], "dataset_key": "intermittent"},
    BUILTIN["demo"]["label"]: {**BUILTIN["demo"], "dataset_key": "demo"},
}
DETECTOR_HELP = {
    "Simple flow rule": "Flow more than 25% above expected. Very few false alarms, misses small leaks.",
    "Flow + pressure rule": "Flow clearly up and pressure down together. Best balance on the simulated data.",
    "Night flow (MNF)": "Compares 02:00-04:00 inflow with previous nights. The classic utility check; "
    "decides once per night.",
    "CUSUM on flow": "Builds up evidence hour by hour. Catches the smallest leaks; alarms run on "
    "after a repair.",
    "Isolation Forest": "Machine-learning anomaly detector on flow and pressure deviation.",
    "Isolation Forest + persistence": "Isolation Forest that also sees how long flow has been high "
    "(6 h and 24 h averages).",
    "Vote (k of 4)": "Alarms when at least 2 of flow + pressure, night flow, CUSUM and Isolation Forest "
    "agree within 24 h. Most consistent across tests, including supply cuts.",
}

HOW_AI_WORKS = """
It learns each zone's normal flow and pressure for every hour and weekday or weekend
from the earlier training days (about 60 days on the simulated network). The
**Isolation Forest** then scores how unusual each hour's combination of
flow-up and pressure-down is compared with that history. What it never sees:
the leak labels — those are used only afterwards to score results. Limits:
simulated data only; it does not locate the pipe inside a zone; small leaks
under about 5% of inflow are often missed; and hours with long supply cuts
or refills are masked so refill surges are not mistaken for bursts.
See [docs/MODEL_CARD.md](docs/MODEL_CARD.md).
"""

st.set_page_config(page_title="AquaWatch Jamaica", page_icon="💧", layout="wide")
st.warning(config.SIMULATED_DATA_BANNER)
st.title("AquaWatch Jamaica")
st.caption(
    f"{config.PRODUCT_CLAIM} Research prototype on simulated data. "
    "An alert means *investigate this zone*, not *a leak is confirmed*."
)


@st.cache_data(show_spinner=False)
def _load_path(path: str) -> pd.DataFrame:
    return load_sensor_csv(path)


@st.cache_data(show_spinner=False)
def _load_upload(data: bytes) -> pd.DataFrame:
    # Cached on the file's bytes, so a different upload always reloads.
    return load_uploaded_csv(data)


@st.cache_resource(show_spinner="Fitting detectors on the training window (once per dataset)...")
def _fit_resource(path: str, data_sha: str, cutoff: str, fingerprint: str) -> FittedDetectors:
    """Fitted detectors keyed by path, file hash, cutoff and settings fingerprint."""
    del data_sha, fingerprint  # keys only — values enforce cache identity
    train, test = chronological_split(load_sensor_csv(path), cutoff)
    return fit_detectors(train, test)


@st.cache_data(show_spinner="Scoring the held-out window with fitted detectors...")
def _score_live(path: str, data_sha: str, cutoff: str, fingerprint: str) -> tuple[pd.DataFrame, int]:
    fitted = _fit_resource(path, data_sha, cutoff, fingerprint)
    train, test = chronological_split(load_sensor_csv(path), cutoff)
    return score_with(fitted, test), len(train)


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Data")
    choice = st.radio("Dataset", [*DATASETS, UPLOAD], index=0)
    uploaded = st.file_uploader("CSV file", type=["csv"]) if choice == UPLOAD else None

    st.header("Detector")
    names = list(METHODS)
    detector = st.selectbox(
        "Raise alerts with",
        names,
        index=names.index(cfg.app.default_detector),
        help="All detectors are scored in the Metrics tab; this one drives Overview, Alerts and Chart.",
    )
    st.caption(DETECTOR_HELP.get(detector, "See docs/MODEL_CARD.md for how this detector works."))
    st.markdown("---")
    st.caption("Labels are used only to score results, never to train.")

# ---------------------------------------------------------------- load + score
score_source = "live"
prepared_at = ""
try:
    if choice == UPLOAD:
        if uploaded is None:
            st.info("Upload a CSV with the AquaWatch columns to begin (see data/AquaWatch_Data_Notes.md).")
            st.stop()
        df = _load_upload(uploaded.getvalue())
        settings = {
            "events": None,
            "flow_unit": "units/h",
            "pressure_unit": "units",
            "dataset_key": None,
            "path": None,
        }
        cutoff = str(
            st.sidebar.date_input(
                "Train on data before",
                value=pd.Timestamp(midpoint_cutoff(df)),
                min_value=df["timestamp"].min(),
                max_value=df["timestamp"].max(),
            )
        )
        with st.spinner("Training live on the uploaded CSV..."):
            train, test = chronological_split(df, cutoff)
            scored = score_all_methods(train, test)
            train_rows = len(train)
        score_source = "live"
    else:
        settings = DATASETS[choice]
        path = Path(settings["path"])
        df = _load_path(str(path))
        cutoff = str(get_settings().dataset(settings["cutoff_key"]).cutoff)
        dataset_key = settings["dataset_key"]
        precomputed = load_precomputed(dataset_key)
        if precomputed is not None:
            scored, meta = precomputed
            train_rows = int((df["timestamp"] < cutoff).sum())
            score_source = "saved"
            prepared_at = meta.prepared_at
        else:
            data_sha = file_sha256(path)
            fingerprint = cfg.fingerprint()
            with st.spinner("Training live (run `aquawatch demo prepare` to speed up the demo)..."):
                scored, train_rows = _score_live(str(path), data_sha, cutoff, fingerprint)
            score_source = "live"

    gaps = find_gaps(df)
    if not gaps.empty:
        st.sidebar.warning(
            f"{int(gaps['missing_readings'].sum())} hourly readings are missing across "
            f"{len(gaps)} zone(s); results near gaps are less reliable."
        )

    scored = scored.copy()
    suspect, dead = int(scored["sensor_suspect"].sum()), int(scored["sensor_dead"].sum())
    if suspect:
        st.sidebar.warning(
            f"{suspect:,} readings look like a sensor fault (flat-lined, zero or no usable baseline); "
            f"check those meters. No leak alarms are raised on the {dead:,} dead (zero/no-baseline) readings."
        )
    if score_source == "saved":
        st.sidebar.success(f"Using saved results (prepared {prepared_at})")
    else:
        st.sidebar.info("Training live (run `aquawatch demo prepare` to speed up the demo)")
except (ValueError, KeyError, FileNotFoundError, pd.errors.ParserError) as exc:
    st.error(f"Could not run AquaWatch on this data: {exc}")
    st.stop()

pred_col = METHODS[detector]
flow_unit, pressure_unit = settings["flow_unit"], settings["pressure_unit"]
volume_unit = flow_unit.split("/")[0]
has_labels = scored["simulated_leak_label"].sum() > 0
incidents = build_event_alerts(
    scored,
    prediction_col=pred_col,
    flow_unit=flow_unit,
    pressure_unit=pressure_unit,
    max_gap_hours=cfg.app.incident_merge_hours,
)
stats = event_scores(scored, pred_col)
test_start, test_end = scored["timestamp"].min(), scored["timestamp"].max()
test_days = (test_end - test_start).days + 1
comparison = compare_methods(scored) if has_labels else None

tab_overview, tab_try, tab_alerts, tab_chart, tab_metrics, tab_insights = st.tabs(
    ["Overview", "Try it", "Alerts", "Chart", "Metrics", "Insights: DMA size"]
)

# ---------------------------------------------------------------- overview
with tab_overview:
    st.subheader(f"Monitoring window: {test_start:%d %b} to {test_end:%d %b %Y} ({test_days} days)")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Zones monitored", scored["zone"].nunique())
    c2.metric("Incidents flagged", len(incidents))
    c3.metric(
        f"Est. extra water flagged ({volume_unit})",
        f"{incidents[f'est_volume_lost_{volume_unit}'].sum():,.0f}" if len(incidents) else "0",
    )
    c4.metric("False alarms per zone-week", f"{stats['false_alarms_per_zone_week']:.1f}")
    if has_labels and comparison is not None:
        st.info(ai_vs_rule_verdict(comparison).split(". ")[0] + ".")
        st.markdown(
            f"**{detector}** caught **{stats['events_detected']} of {stats['events_total']}** injected "
            f"leaks in this window (median {stats['median_hours_to_detect']:.0f} h after the leak began). "
            f"{stats['alarm_episodes'] - stats['false_episodes']} of {stats['alarm_episodes']} raw "
            "alarms overlapped a real leak."
        )
    st.caption(
        f"Learned the normal pattern from {train_rows:,} readings before {cutoff}; "
        f"scored {len(scored):,} readings from then on. Expected flow is looked up by zone, "
        f"hour and {'weekday/weekend' if cfg.profile.by == 'day_type' else cfg.profile.by}. "
        f"Settings fingerprint {cfg.fingerprint()}."
    )
    if len(incidents):
        by_zone = (
            incidents.groupby("zone")
            .agg(incidents=("priority", "size"), volume=(f"est_volume_lost_{volume_unit}", "sum"))
            .reset_index()
            .sort_values("volume", ascending=False)
            .round({"volume": 0})
        )
        st.markdown("**Where to look first**")
        st.dataframe(
            by_zone.rename(columns={"volume": f"est. extra water ({volume_unit})"}),
            hide_index=True,
            width="stretch",
        )
    if scored["supply_off"].any():
        supply_hours = (
            scored.groupby("zone")
            .agg(
                supply_hours=("supply_off", lambda off: int((~off).sum())),
                cut_hours=("supply_off", "sum"),
                refill_hours=("refill", "sum"),
            )
            .assign(share_supplied=lambda d: d["supply_hours"] / (d["supply_hours"] + d["cut_hours"]))
            .reset_index()
        )
        st.markdown("**Supply hours** (cuts and the refill hours after them raise no leak alarms)")
        st.dataframe(
            supply_hours,
            hide_index=True,
            width="stretch",
            column_config={
                "share_supplied": st.column_config.NumberColumn("share supplied", format="percent")
            },
        )

# ---------------------------------------------------------------- try it (before-and-after)
with tab_try:
    st.subheader("Try it: inject a leak")
    st.caption(
        "Adds extra flow (and optional pressure drop) to a **copy** of the held-out window only. "
        "Detectors are not re-trained. An alarm means *flagged for investigation*, not *leak confirmed*."
    )
    if choice == UPLOAD or settings.get("path") is None:
        st.info("Pick a built-in dataset to use the inject demo (upload path stays live-scored only).")
    else:
        zones = sorted(scored["zone"].unique())
        c1, c2, c3 = st.columns(3)
        inj_zone = c1.selectbox("Zone", zones, key="try_zone")
        inj_start = c2.date_input(
            "Start date",
            value=test_start.date(),
            min_value=test_start.date(),
            max_value=test_end.date(),
            key="try_start_date",
        )
        inj_hour = c3.number_input("Start hour (0–23)", min_value=0, max_value=23, value=6, key="try_hour")
        c4, c5, c6 = st.columns(3)
        inj_pct = c4.slider("Leak size (% of zone mean inflow)", 3, 30, 10, key="try_pct")
        inj_hours = c5.slider("Duration (hours)", 6, 72, 24, key="try_hours")
        inj_pressure = c6.checkbox(
            "Also drop pressure",
            value=True,
            help=f"Pressure is reduced by about {PRESSURE_DROP_SCALE:.0%} × leak fraction "
            "of the measured reading (simple orifice-style assumption, not a hydraulic calibration).",
        )
        run_inject = st.button("Inject and compare", type="primary")
        if run_inject:
            path = Path(settings["path"])
            data_sha = file_sha256(path)
            fingerprint = cfg.fingerprint()
            fitted = _fit_resource(str(path), data_sha, cutoff, fingerprint)
            train, test = chronological_split(_load_path(str(path)), cutoff)
            start_ts = pd.Timestamp(inj_start) + pd.Timedelta(hours=int(inj_hour))
            after_test = inject_leak(
                test,
                zone=inj_zone,
                start=start_ts,
                hours=int(inj_hours),
                pct=float(inj_pct),
                pressure_drop=bool(inj_pressure),
            )
            before = score_with(fitted, test)
            after = score_with(fitted, after_test)
            inject_end = start_ts + pd.Timedelta(hours=inj_hours)
            before_z = before[
                (before["zone"] == inj_zone) & before["timestamp"].between(start_ts, inject_end)
            ]
            before_alarms = int(before_z[pred_col].sum())
            after_window = after[
                (after["zone"] == inj_zone)
                & after["timestamp"].between(start_ts, start_ts + pd.Timedelta(hours=inj_hours - 1))
            ]
            flagged = bool(after_window[pred_col].sum() > 0)
            first_alarm = after_window.loc[after_window[pred_col] == 1, "timestamp"].min()
            hours_to = (first_alarm - start_ts) / pd.Timedelta(hours=1) if pd.notna(first_alarm) else None
            after_incidents = build_event_alerts(
                after,
                prediction_col=pred_col,
                flow_unit=flow_unit,
                pressure_unit=pressure_unit,
                max_gap_hours=cfg.app.incident_merge_hours,
            )
            match = after_incidents[
                (after_incidents["zone"] == inj_zone)
                & (after_incidents["start"] <= start_ts + pd.Timedelta(hours=inj_hours))
                & (after_incidents["end"] >= start_ts)
            ]
            left, right = st.columns(2)
            left.markdown("**Before**")
            left.write(
                f"{detector} flagged **{before_alarms}** hour(s) in this zone during the inject window "
                "before the change."
            )
            right.markdown("**After**")
            if flagged:
                right.write(
                    f"**Flagged for investigation** by {detector}"
                    + (f" after **{hours_to:.0f} h**." if hours_to is not None else ".")
                )
                if len(match):
                    row = match.iloc[0]
                    right.write(f"Reason: {row['reason']}")
                    vol_col = f"est_volume_lost_{volume_unit}"
                    if vol_col in row:
                        right.write(f"Estimated extra water: **{row[vol_col]:,.0f} {volume_unit}**.")
            else:
                right.write(
                    f"**Not flagged** by {detector} in the inject window. "
                    "Small leaks are an honest limit of these detectors."
                )
            others = []
            for name, col in METHODS.items():
                if name == detector:
                    continue
                if after_window[col].sum() > 0:
                    others.append(name)
            if others:
                st.caption("Also flagged by: " + "; ".join(others))
            else:
                st.caption("No other detectors flagged this inject in-window.")

            chart_end = start_ts + pd.Timedelta(hours=max(inj_hours, 24) + 24)
            z = after[
                (after["zone"] == inj_zone)
                & after["timestamp"].between(start_ts - pd.Timedelta(days=1), chart_end)
            ].sort_values("timestamp")
            fig = make_subplots(
                rows=2,
                cols=1,
                shared_xaxes=True,
                vertical_spacing=0.06,
                subplot_titles=(f"Inflow ({flow_unit})", f"Pressure ({pressure_unit})"),
            )
            fig.add_trace(
                go.Scatter(
                    x=z["timestamp"], y=z["flow_index"], name="measured flow", line={"color": "#1f6fb2"}
                ),
                row=1,
                col=1,
            )
            alarms = z[z[pred_col] == 1]
            fig.add_trace(
                go.Scatter(
                    x=alarms["timestamp"],
                    y=alarms["flow_index"],
                    mode="markers",
                    name="flagged hour",
                    marker={"color": "#d1495b", "size": 7},
                ),
                row=1,
                col=1,
            )
            fig.add_trace(
                go.Scatter(
                    x=z["timestamp"],
                    y=z["pressure_index"],
                    name="measured pressure",
                    line={"color": "#2a9d8f"},
                ),
                row=2,
                col=1,
            )
            fig.add_vrect(
                x0=start_ts,
                x1=start_ts + pd.Timedelta(hours=inj_hours),
                fillcolor="#d1495b",
                opacity=0.12,
                line_width=0,
                row="all",
                col=1,
            )
            fig.update_layout(
                height=480,
                margin={"l": 10, "r": 10, "t": 40, "b": 10},
                legend={"orientation": "h", "y": -0.08},
            )
            st.plotly_chart(fig, width="stretch")
            st.caption("Shaded band = injected period. Red dots = hours flagged for investigation.")

# ---------------------------------------------------------------- alerts
with tab_alerts:
    st.subheader(f"Incidents to investigate ({detector})")
    st.caption(
        f"Alarms in the same zone less than {cfg.app.incident_merge_hours} h apart are merged into one "
        "incident and ranked by estimated extra water. Extra flow is measured against the zone's "
        "usual level for that hour and day type."
    )
    if incidents.empty:
        st.info("No incidents in this window.")
    else:
        zones_sel = st.multiselect("Zones", sorted(incidents["zone"].unique()))
        view = incidents if not zones_sel else incidents[incidents["zone"].isin(zones_sel)]
        if has_labels and st.checkbox("Hide alarms that matched no injected leak", value=False):
            view = view[view["matches_injected_leak"] != "no (false alarm)"]
        if not has_labels:
            view = view.drop(columns=["matches_injected_leak"])
        st.dataframe(
            view,
            hide_index=True,
            width="stretch",
            column_config={
                "start": st.column_config.DatetimeColumn(format="ddd D MMM, HH:mm"),
                "end": st.column_config.DatetimeColumn(format="ddd D MMM, HH:mm"),
                f"extra_flow_{flow_unit}": st.column_config.NumberColumn(
                    f"extra flow ({flow_unit})", format="%.1f"
                ),
                f"est_volume_lost_{volume_unit}": st.column_config.NumberColumn(
                    f"est. extra water ({volume_unit})", format="%.0f"
                ),
                "peak_flow_rise": st.column_config.NumberColumn("peak flow rise", format="percent"),
                f"pressure_change_{pressure_unit}": st.column_config.NumberColumn(
                    f"pressure change ({pressure_unit})", format="%.1f"
                ),
                "matches_injected_leak": "matches injected leak?",
            },
        )
        with st.expander("Hour-by-hour flagged readings"):
            hourly = build_alert_table(scored, prediction_col=pred_col, source=detector)
            hourly = hourly.drop(columns=["rank_score"], errors="ignore")
            st.dataframe(hourly, hide_index=True, width="stretch")

# ---------------------------------------------------------------- chart
with tab_chart:
    zones = sorted(scored["zone"].unique())
    busiest = incidents["zone"].value_counts().idxmax() if len(incidents) else zones[0]
    default_zone_idx = zones.index(busiest)

    incident_options = ["(none — pick zone and dates)"]
    incident_lookup: dict[str, pd.Series] = {}
    if len(incidents):
        for row in incidents.itertuples():
            label = (
                f"#{int(row.priority)} {row.zone} "
                f"{pd.Timestamp(row.start):%d %b %H:%M}–{pd.Timestamp(row.end):%d %b %H:%M}"
            )
            incident_options.append(label)
            incident_lookup[label] = row

    pick = st.selectbox("Incident", incident_options, key="chart_incident")
    if pick != incident_options[0]:
        chosen = incident_lookup[pick]
        zone_default = str(chosen.zone)
        win_start = (pd.Timestamp(chosen.start) - pd.Timedelta(days=2)).to_pydatetime()
        win_end = (pd.Timestamp(chosen.end) + pd.Timedelta(days=2)).to_pydatetime()
        win_start = max(win_start, test_start.to_pydatetime())
        win_end = min(win_end, test_end.to_pydatetime())
        default_zone_idx = zones.index(zone_default)
    else:
        win_start = test_start.to_pydatetime()
        win_end = min(test_end, test_start + pd.Timedelta(days=14)).to_pydatetime()

    left, right = st.columns([1, 2])
    zone = left.selectbox("Zone", zones, index=default_zone_idx, key="chart_zone")
    window = right.slider(
        "Dates",
        min_value=test_start.to_pydatetime(),
        max_value=test_end.to_pydatetime(),
        value=(win_start, win_end),
        format="DD MMM",
        key="chart_dates",
    )
    z = scored[(scored["zone"] == zone) & scored["timestamp"].between(*window)].sort_values("timestamp")

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.06,
        subplot_titles=(f"Inflow ({flow_unit})", f"Pressure ({pressure_unit})"),
    )
    fig.add_trace(
        go.Scatter(
            x=z["timestamp"],
            y=z["expected_flow"],
            name="expected flow",
            line={"color": "#9aa5b1", "dash": "dot"},
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=z["timestamp"], y=z["flow_index"], name="measured flow", line={"color": "#1f6fb2"}),
        row=1,
        col=1,
    )
    alarms = z[z[pred_col] == 1]
    fig.add_trace(
        go.Scatter(
            x=alarms["timestamp"],
            y=alarms["flow_index"],
            mode="markers",
            name=f"alarm ({detector})",
            marker={"color": "#d1495b", "size": 7},
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=z["timestamp"],
            y=z["expected_pressure"],
            name="expected pressure",
            line={"color": "#9aa5b1", "dash": "dot"},
            showlegend=False,
        ),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=z["timestamp"], y=z["pressure_index"], name="measured pressure", line={"color": "#2a9d8f"}
        ),
        row=2,
        col=1,
    )
    # Detector incidents (light red) for the selected detector in this zone.
    zone_incidents = incidents[incidents["zone"] == zone] if len(incidents) else incidents
    for ev in zone_incidents.itertuples():
        fig.add_vrect(
            x0=ev.start,
            x1=pd.Timestamp(ev.end) + pd.Timedelta(hours=1),
            fillcolor="#d1495b",
            opacity=0.10,
            line_width=0,
            row="all",
            col=1,
        )
    if has_labels:
        leaks = true_events(z)
        for ev in leaks.itertuples():
            fig.add_vrect(
                x0=ev.start,
                x1=ev.end + pd.Timedelta(hours=1),
                fillcolor="#f4a261",
                opacity=0.18,
                line_width=0,
                row="all",
                col=1,
            )
    fig.update_layout(
        height=560, margin={"l": 10, "r": 10, "t": 40, "b": 10}, legend={"orientation": "h", "y": -0.08}
    )
    st.plotly_chart(fig, width="stretch")
    st.caption(
        "Dotted lines are the zone's usual level for that hour and day type. "
        "Light red bands are incidents the selected detector flagged. "
        + ("Orange bands are the injected leaks (simulation ground truth). " if has_labels else "")
        + "Red dots are hours the selected detector flagged."
    )

# ---------------------------------------------------------------- metrics
with tab_metrics:
    st.subheader("Does the AI beat the simple rule?")
    if has_labels and comparison is not None:
        st.write(ai_vs_rule_verdict(comparison))
        st.subheader("How every detector did on this window (simulated data only)")
        st.caption(
            "Scored per leak event. An alarm episode is a run of flagged hours in one zone. Ranges are exact "
            "95% confidence intervals. The random row raises as many alarms as Isolation Forest, just as "
            "long, at random times: the floor any detector must beat. Read leaks caught together with false "
            "alarms: long leaks make recall easy to game. Point-wise precision/recall are shown last and "
            "must not be quoted alone."
        )
        st.dataframe(format_comparison(comparison), hide_index=True, width="stretch")
        events_path = settings.get("events")
        if events_path is not None and Path(events_path).exists():
            st.markdown("**Leaks caught, by size** (leak flow as % of the zone's average inflow)")
            events_table = pd.read_csv(events_path)
            st.dataframe(
                detection_by_leak_size(scored, METHODS, events_table), hide_index=True, width="stretch"
            )
        elif has_labels and settings.get("dataset_key") == "demo":
            st.caption(
                "This demo CSV has hourly leak labels but no separate events file; "
                "event counts above come from the labels."
            )
    else:
        st.info("This data has no leak labels, so detectors cannot be scored. Alerts still work.")
    with st.expander("How the AI works"):
        st.markdown(HOW_AI_WORKS)
    st.warning("Simulated test only; not validated on NWC sensor data.")

# ---------------------------------------------------------------- insights
with tab_insights:
    st.subheader("How small must a metered zone (DMA) be?")
    st.caption(
        "From scripts/dma_sizing_study.py: zones of 10-200 m³/h simulated side by side, each with leaks "
        "of 2, 5 and 10 m³/h, over 4 seeds, with the last 60 days held out. Demand noise follows "
        "customer count (assumed 600 L per customer per day). Independent of the dataset chosen in the "
        "sidebar."
    )
    sizing_csv = config.SIM_DIR / "sizing" / "dma_sizing_results.csv"
    share_csv = config.SIM_DIR / "sizing" / "dma_sizing_by_leak_share.csv"
    if not sizing_csv.exists():
        st.info("Run scripts/dma_sizing_study.py (simulate, then analyse) to create these results.")
    else:
        sizing = pd.read_csv(sizing_csv)
        st.markdown(
            "**Rule of thumb:** a leak is caught within a day almost every time once it is about "
            "**20% or more of the zone's average inflow**, and mostly missed below 10%. So to catch a "
            "leak of *L* m³/h quickly, keep zones to about **5 × L** m³/h. For a 5 m³/h leak that is "
            "about 25 m³/h, roughly 1,000 customers."
        )
        pick = st.selectbox(
            "Detector", list(METHODS), index=list(METHODS).index(detector), key="insights_detector"
        )
        part = sizing[sizing["method"] == pick].assign(rate=lambda d: d["caught_24h"] / d["leaks"])
        grid = part.pivot(index="zone_m3h", columns="leak_m3h", values="rate").sort_index()
        counts = part.pivot(index="zone_m3h", columns="leak_m3h", values="leaks").sort_index()
        caught = part.pivot(index="zone_m3h", columns="leak_m3h", values="caught_24h").sort_index()
        text = caught.astype(int).astype(str) + "/" + counts.astype(int).astype(str)
        heat = go.Figure(
            go.Heatmap(
                z=grid.to_numpy(),
                x=[f"{c:g} m³/h leak" for c in grid.columns],
                y=[f"{r:g} m³/h zone" for r in grid.index],
                text=text.to_numpy(),
                texttemplate="%{text}",
                colorscale="Blues",
                zmin=0,
                zmax=1,
                colorbar={"title": "caught<br>within 24 h"},
            )
        )
        heat.update_layout(height=380, margin={"l": 10, "r": 10, "t": 10, "b": 10})
        st.plotly_chart(heat, width="stretch")
        fa = part.groupby("zone_m3h")["false_alarms_per_week"].first()
        st.caption(
            "Cells show leaks caught within 24 h out of leaks tested. False alarms per zone-week for "
            f"{pick}: " + ", ".join(f"{z:g} m³/h: {v:.2f}" for z, v in fa.items()) + "."
        )
        if share_csv.exists():
            st.markdown("**All detectors, by leak size as a share of zone inflow** (caught within 24 h)")
            st.dataframe(pd.read_csv(share_csv), hide_index=True, width="stretch")
        st.warning(
            "Simulated network, not calibrated to NWC. Small samples per cell (4-12 leaks). "
            "Use this to plan DMA sizes for a pilot, then confirm on real data."
        )

# Expose for AppTest timing helpers (not shown in UI).
st.session_state["_aquawatch_score_source"] = score_source
st.session_state["_aquawatch_load_note"] = prepared_at or score_source
