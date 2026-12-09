"""AquaWatch Jamaica: Streamlit test product.

Owners: Jason Williams (layout) / Romaro Dixion (charts & demo controls)

Run:
    python -m streamlit run app.py
"""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from aquawatch import assistant, config
from aquawatch.alerts import build_alert_table, build_event_alerts
from aquawatch.api_client import NEXT_STEP, ApiClient, ApiError, ApiUnavailable, base_url
from aquawatch.data_loader import (
    chronological_split,
    load_sensor_csv,
    load_uploaded_csv,
    midpoint_cutoff,
)
from aquawatch.demo import BUILTIN, file_sha256, load_precomputed, precomputed_status
from aquawatch.errors import DataError
from aquawatch.locations import ZoneMap, load_zone_map
from aquawatch.metrics import (
    METHODS,
    RANDOM_NAME,
    ai_vs_rule_headline,
    ai_vs_rule_verdict,
    compare_methods,
    detection_by_leak_size,
    event_scores,
    format_comparison,
    true_events,
)
from aquawatch.pipeline import FittedDetectors, fit_detectors, score_all_methods, score_with
from aquawatch.plain_report import (
    crew_brief,
    incident_facts,
    investigation_brief,
    priority_brief,
    scorecard_facts,
    summarize_comparison,
    summarize_incident,
)
from aquawatch.schema import find_gaps
from aquawatch.settings import get_settings
from aquawatch.whatif import PRESSURE_DROP_SCALE, compare_inject, inject_leak

cfg = get_settings()

UPLOAD = "Upload a CSV"
# Short sidebar labels → meta (dataset_key maps to aquawatch.demo.BUILTIN for precompute).
# Long BUILTIN labels stay in captions so the radio stays scannable.
DATASETS = {
    BUILTIN["simulated"]["sidebar_label"]: {
        **BUILTIN["simulated"],
        "dataset_key": "simulated",
        "caption": "WNTR · 120 days · 40 test leaks",
    },
    BUILTIN["intermittent"]["sidebar_label"]: {
        **BUILTIN["intermittent"],
        "dataset_key": "intermittent",
        "caption": "Zones 04–05 · intermittent supply",
    },
    BUILTIN["demo"]["sidebar_label"]: {
        **BUILTIN["demo"],
        "dataset_key": "demo",
        "caption": "14-day CSV · small starter set",
    },
}
DETECTOR_HELP = {
    "Simple flow rule": "Flow more than 25% above expected. Very few false alarms, misses small leaks.",
    "Flow + pressure rule": "Flow clearly up and pressure down together. Fast (flags within hours) "
    "with few false alarms.",
    "Night flow (MNF)": "Compares 02:00-04:00 inflow with previous nights. The classic utility check; "
    "decides once per night.",
    "CUSUM on flow": "Builds up evidence hour by hour. Catches the smallest leaks; alarms run on "
    "after a repair.",
    "Isolation Forest": "Machine-learning anomaly detector on flow and pressure deviation.",
    "Isolation Forest + persistence": "Isolation Forest that also sees how long flow has been high "
    "(6 h and 24 h averages).",
    "Isolation Forest + neighbours": "Isolation Forest that also sees the mean flow deviation of "
    "other zones at the same hour (shared-network signal; label-free).",
    "Vote (k of 4)": "Alarms when at least 2 of flow + pressure, night flow, CUSUM and Isolation Forest "
    "agree within 24 h. Most consistent across tests, including supply cuts.",
}

HOW_AI_WORKS = """
**First it learns what normal looks like.** AquaWatch studies the earlier weeks of readings
(about 60 days on the simulated network) to learn how much water normally flows into each
area, and at what pressure, for every hour, on weekdays and at weekends.

**Then it checks every new hour.** The AI (a method called an *Isolation Forest*) asks:
*how unusual is this hour, compared with everything I have seen?* An hour with much more
water going in and lower pressure than normal looks very unusual, so it gets a warning.

**It is never shown the answers.** The test leaks are only used afterwards, to mark how
well it did.

**What it cannot do (yet):** it has only been tested on simulated data; it says which
*area* to check, not which pipe; leaks smaller than about 5% of an area's normal water
are often missed; and hours when the supply is switched off, or refilling afterwards,
are ignored so they are not mistaken for leaks.
More detail: [docs/MODEL_CARD.md](docs/MODEL_CARD.md).
"""

# One palette for every chart, matching the dark theme in .streamlit/config.toml.
COLORS = {
    "measured_flow": "#3B82F6",
    "measured_pressure": "#22D3EE",
    "usual": "#94A3B8",
    "flagged": "#F87171",
    "true_leak": "#FBBF24",
    "accent": "#8B5CF6",
    "muted_bar": "#26344D",
}
# Zone colours for stacked charts: clearly different hues, led by the water blues.
ZONE_COLORS = ["#3B82F6", "#22D3EE", "#8B5CF6", "#34D399", "#FBBF24", "#F472B6", "#93C5FD", "#A78BFA"]
CHART_FONT = {"size": 14}
PLOT_CONFIG = {"displayModeBar": False}  # cleaner on a projector; hover still works

# Rule-based checks vs machine learning, so a non-technical reader knows which is "the AI".
DETECTOR_KIND = {
    "Isolation Forest": "AI",
    "Isolation Forest + persistence": "AI",
    "Isolation Forest + neighbours": "AI",
    "Vote (k of 4)": "AI + rules",
}

# Dashboard cards. Only keyed containers (.st-key-*) and the metric tile are styled;
# colours and fonts come from .streamlit/config.toml.
DASHBOARD_CSS = """
<style>
.st-key-hero {
  background: linear-gradient(120deg, #1E40AF 0%, #2563EB 45%, #0891B2 100%);
  border-radius: 22px;
  padding: 1.85rem 1.85rem 1.7rem;
  box-shadow: 0 18px 48px rgba(37, 99, 235, 0.28);
}
.st-key-hero h1, .st-key-hero h2, .st-key-hero h3, .st-key-hero h4,
.st-key-hero p, .st-key-hero strong, .st-key-hero span, .st-key-hero label { color: #FFFFFF !important; }
/* Headline metrics: equal-height glass tiles, clear label → value → note. */
.st-key-hero [data-testid="stHorizontalBlock"] {
  gap: 0.9rem !important;
  align-items: stretch !important;
}
.st-key-hero [data-testid="stColumn"] > div {
  height: 100%;
}
.st-key-hero [data-testid="stMetric"] {
  background: rgba(8, 20, 42, 0.42);
  border: 1px solid rgba(255, 255, 255, 0.32);
  border-radius: 16px;
  padding: 1.15rem 1.2rem 1.05rem !important;
  box-sizing: border-box;
  min-width: 0;
  height: 100%;
  display: flex !important;
  flex-direction: column;
  gap: 0.35rem;
  overflow: visible;
}
.st-key-hero [data-testid="stMetricLabel"] {
  margin: 0 !important;
}
.st-key-hero [data-testid="stMetricLabel"] p {
  font-size: 0.88rem !important;
  font-weight: 600 !important;
  letter-spacing: 0.01em;
  opacity: 0.96;
  line-height: 1.35 !important;
  white-space: normal !important;
  word-break: normal !important;
  overflow-wrap: break-word !important;
  text-overflow: unset !important;
}
.st-key-hero [data-testid="stMetricValue"] {
  margin: 0.15rem 0 0.2rem !important;
}
.st-key-hero [data-testid="stMetricValue"] > div {
  font-size: clamp(1.55rem, 2.4vw, 1.95rem) !important;
  font-weight: 700 !important;
  line-height: 1.15 !important;
  font-variant-numeric: tabular-nums;
}
.st-key-hero [data-testid="stMetricDelta"] {
  background: rgba(255, 255, 255, 0.22) !important;
  border: 1px solid rgba(255, 255, 255, 0.36);
  border-radius: 999px;
  padding: 0.35rem 0.85rem !important;
  width: fit-content;
  max-width: 100%;
  margin-top: auto !important;
}
.st-key-hero [data-testid="stMetricDelta"] * {
  color: #F8FBFF !important;
  font-size: 0.78rem !important;
  font-weight: 600 !important;
  line-height: 1.3 !important;
  white-space: normal !important;
  word-break: normal !important;
  overflow-wrap: anywhere !important;
}
[class*="st-key-card_"] {
  background: #111B2E; border: 1px solid #1F2C44; border-radius: 18px;
  padding: 1.1rem 1.25rem 0.6rem; box-shadow: 0 8px 28px rgba(0, 0, 0, 0.25);
}
.card-title { font-size: 1.02rem; font-weight: 650; color: #E6EDF7; margin: 0; }
.card-sub { font-size: 0.86rem; color: #8FA3BF; margin: 0.1rem 0 0.2rem; }
.card-big { font-size: 1.9rem; font-weight: 750; color: #FFFFFF; margin: 0.2rem 0 0; line-height: 1.1; }
.zone-big { font-size: 1.25rem; font-weight: 700; color: #FFFFFF; margin: 0.3rem 0 0; }
.card-big small { font-size: 0.85rem; font-weight: 500; color: #8FA3BF; margin-left: 0.4rem; }
/* Sidebar: roomier radios, clearer method note, stronger caption contrast. */
.st-key-sidebar_dataset [role="radiogroup"] label {
  padding: 0.35rem 0.15rem !important;
  align-items: flex-start !important;
}
.st-key-sidebar_dataset [role="radiogroup"] label p {
  line-height: 1.4 !important;
  font-weight: 600 !important;
}
.st-key-sidebar_dataset [data-testid="stCaptionContainer"],
.st-key-sidebar_dataset [data-testid="stCaptionContainer"] p {
  color: #9EB4CE !important;
  line-height: 1.35 !important;
  margin-top: 0.05rem !important;
}
.st-key-sidebar_method_note {
  background: rgba(59, 130, 246, 0.12);
  border: 1px solid rgba(96, 165, 250, 0.3);
  border-radius: 12px;
  padding: 0.75rem 0.9rem 0.65rem;
  margin-top: 0.15rem;
}
.st-key-sidebar_method_note p,
.st-key-sidebar_method_note span {
  color: #D7E6F8 !important;
  line-height: 1.45 !important;
  font-size: 0.9rem !important;
}
.st-key-sidebar_method_note [data-testid="stCaptionContainer"] p {
  color: #A8C0D8 !important;
  font-size: 0.82rem !important;
  margin-top: 0.35rem !important;
}
.st-key-sidebar_safe p {
  color: #A8C0D8 !important;
  line-height: 1.45 !important;
}
</style>
"""

st.set_page_config(page_title="AquaWatch Jamaica", page_icon=":material/water_drop:", layout="wide")
st.html(DASHBOARD_CSS)
st.warning(config.SIMULATED_DATA_BANNER, icon=":material/science:")
st.title("AquaWatch Jamaica", icon=":material/water_drop:")
st.caption(
    "Spots **water supply zones whose flow and pressure look unusual**, so a crew knows "
    "where to check first. An alert means *investigate this zone*, not *a leak is confirmed*."
)


def card_header(title: str, subtitle: str = "", big: str = "", big_note: str = "") -> None:
    """Title, optional big number and subtitle at the top of a dashboard card."""
    html = f'<p class="card-title">{title}</p>'
    if big:
        html += f'<p class="card-big">{big}<small>{big_note}</small></p>'
    if subtitle:
        html += f'<p class="card-sub">{subtitle}</p>'
    st.html(html)


def style_fig(fig: go.Figure, height: int, *, legend: bool = False) -> go.Figure:
    """Shared dark-card chart styling: transparent, light grid, compact margins."""
    fig.update_layout(
        height=height,
        font=CHART_FONT,
        margin={"l": 6, "r": 6, "t": 10, "b": 6},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=legend,
        legend={"orientation": "h", "y": -0.2, "x": 0.5, "xanchor": "center"},
        bargap=0.35,
    )
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(gridcolor="rgba(148,163,184,0.12)", zeroline=False)
    return fig


@st.cache_data(show_spinner=False)
def _load_path(path: str) -> pd.DataFrame:
    return load_sensor_csv(path)


@st.cache_data(show_spinner=False)
def _load_upload(data: bytes) -> pd.DataFrame:
    # Cached on the file's bytes, so a different upload always reloads.
    return load_uploaded_csv(data)


@st.cache_resource(show_spinner="Getting the pretend-leak test ready (one-off setup)…")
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
    with st.container(border=True, key="sidebar_dataset"):
        st.subheader("Data", icon=":material/database:")
        choice = st.radio(
            "Which water readings?",
            [*DATASETS, UPLOAD],
            captions=[*[DATASETS[name]["caption"] for name in DATASETS], "Your own AquaWatch columns"],
            index=0,
            width="stretch",
            help="All built-in data is simulated. Upload a CSV with the AquaWatch columns to try your own.",
        )
        uploaded = st.file_uploader("CSV file", type=["csv"]) if choice == UPLOAD else None
        with st.expander("Map positions (optional)", icon=":material/map:"):
            st.caption(
                "Put each area on a real map: a CSV with zone, latitude, longitude (and optional name), "
                "plus optional GeoJSON boundaries with a 'zone' property. Template: "
                "data/templates/zone_locations_template.csv. Without one, the built-in data uses "
                "made-up positions."
            )
            loc_points = st.file_uploader("Zone locations (CSV)", type=["csv"], key="loc_points")
            loc_shapes = st.file_uploader(
                "Zone boundaries (GeoJSON)", type=["geojson", "json"], key="loc_shapes"
            )

    st.space("small")
    with st.container(border=True, key="sidebar_method"):
        st.subheader("How to spot problems", icon=":material/tune:")
        names = list(METHODS)
        detector = st.selectbox(
            "Method",
            names,
            index=names.index(cfg.app.default_detector),
            width="stretch",
            help="Every method is compared in the 'How well it works' tab; this one drives the other tabs.",
        )
        kind = DETECTOR_KIND.get(detector, "Simple check")
        blurb = DETECTOR_HELP.get(detector, "See docs/MODEL_CARD.md for how this detector works.")
        with st.container(key="sidebar_method_note"):
            st.markdown(f"**{kind}.** {blurb}")
            st.caption(
                "Not sure? Keep the default: it was chosen in advance and is a solid all-round choice. "
                "Compare every method in the 'How well it works' tab."
            )

    st.space("medium")
    with st.container(key="sidebar_safe"):
        st.caption(
            ":material/lock: Leak labels are used only to score results, never to train. "
            "Not connected to any real utility system."
        )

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
        stale_reason = "" if precomputed is not None else precomputed_status(dataset_key)
        if precomputed is not None:
            scored, meta = precomputed
            train_rows = int((df["timestamp"] < cutoff).sum())
            score_source = "saved"
            prepared_at = meta.prepared_at
        else:
            data_sha = file_sha256(path)
            fingerprint = cfg.fingerprint()
            with st.spinner("Learning the normal pattern (first load only, about 20 seconds)..."):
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
        when = pd.Timestamp(prepared_at).tz_convert(None) if prepared_at else None
        st.sidebar.caption(
            ":material/bolt: Using saved results"
            + (f", prepared {when:%d %b %Y at %H:%M} UTC" if when is not None else "")
            + ", so nothing trains live."
        )
    else:
        st.sidebar.caption(
            ":material/model_training: Trained live on this server; later visits reuse it. "
            "On your own computer, `aquawatch demo prepare` makes the first load instant."
        )
        if choice != UPLOAD and stale_reason:
            st.sidebar.caption(f"Saved results not used: {stale_reason}.")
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

tab_overview, tab_chat, tab_try, tab_alerts, tab_live, tab_chart, tab_metrics, tab_insights = st.tabs(
    [
        ":material/dashboard: At a glance",
        ":material/forum: Ask AquaWatch",
        ":material/science: Try a pretend leak",
        ":material/notifications: Warnings",
        ":material/sensors: Live warnings",
        ":material/show_chart: One area over time",
        ":material/fact_check: How well it works",
        ":material/grid_view: How big should areas be?",
    ]
)
vol_col = f"est_volume_lost_{volume_unit}"
n_zones = scored["zone"].nunique()


def _chat_context() -> str:
    """What the app is showing, so the assistant can talk about the same numbers."""
    lines = [
        f"Readings: {choice}. Method raising warnings: {detector}.",
        f"Period checked: {test_start:%d %b %Y} to {test_end:%d %b %Y} ({test_days} days), {n_zones} areas.",
        f"Warnings: {len(incidents)}; estimated extra water in all warnings: "
        f"{(float(incidents[vol_col].sum()) if len(incidents) else 0.0):,.0f} {volume_unit}.",
    ]
    if has_labels:
        lines.append(
            f"Test leaks found: {stats['events_detected']} of {stats['events_total']}; "
            f"false warnings per area per week: {stats['false_alarms_per_zone_week']:.1f}."
        )
        if comparison is not None:
            lines.append(f"AI vs simple check: {ai_vs_rule_headline(comparison)}")
    for row in incidents.head(5).to_dict("records"):
        lines.append(
            f"Warning #{int(row['priority'])}: {row['zone']}, from {pd.Timestamp(row['start']):%d %b %H:%M}, "
            f"{int(row['hours'])} hours, about {float(row[vol_col]):,.0f} {volume_unit} extra. "
            f"{row['reason']}"
        )
    return "\n".join(lines)


def _litres(volume: float) -> str:
    """Add litres next to m³, because most people picture litres more easily."""
    if volume_unit != "m³":
        return ""
    litres = volume * 1000
    if litres >= 1_000_000:
        return f" (about {litres / 1_000_000:,.1f} million litres)"
    return f" (about {litres:,.0f} litres)"


OLYMPIC_POOL_M3 = 2500  # a 50 m Olympic pool holds about 2,500 m³ (2.5 million litres)


def _plain_water(volume: float) -> str:
    """'2.5 million litres' for m³ data; the plain number and unit for uploaded data."""
    if volume_unit != "m³":
        return f"{volume:,.0f} {volume_unit}"
    litres = volume * 1000
    if litres >= 1_000_000:
        return f"{litres / 1_000_000:,.1f} million litres"
    return f"{litres:,.0f} litres"


def _short_water(volume: float) -> tuple[str, str]:
    """A short number and its unit for a small card: ('2.5 million', 'litres'), ('627,000', 'litres')."""
    if volume_unit != "m³":
        return f"{volume:,.0f}", volume_unit
    litres = volume * 1000
    if litres >= 1_000_000:
        return f"{litres / 1_000_000:,.1f} million", "litres"
    return f"{round(litres, -3):,.0f}", "litres"


def _pools(volume: float) -> str:
    """A picture people already have in their head: Olympic swimming pools."""
    if volume_unit != "m³" or volume < OLYMPIC_POOL_M3 / 10:
        return ""
    n = f"{volume / OLYMPIC_POOL_M3:.1f}".rstrip("0").rstrip(".")
    return f"about {n} Olympic swimming pool{'' if n == '1' else 's'}"


# ---------------------------------------------------------------- summary charts
# Status colours (red / amber / green) always come with a word ("Go first", ...),
# so the meaning never rests on colour alone.
VISIT_STATUS = {
    "Go first": COLORS["flagged"],
    "Check soon": "#FBBF24",
    "Looks normal": "#34D399",
}
# Sequential blues for magnitude on the dark page: quiet cells sink into the background.
HEAT_SCALE = [
    [0.0, "#13203A"],
    [0.25, "#1E3A66"],
    [0.55, "#2563EB"],
    [0.8, "#60A5FA"],
    [1.0, "#DBEAFE"],
]


def _visit_status(zone: str, volumes: dict[str, float], first: str | None) -> str:
    if zone not in volumes:
        return "Looks normal"
    return "Go first" if zone == first else "Check soon"


def zone_map_figure(zones: list[str], volumes: dict[str, float], counts: dict[str, int]) -> go.Figure:
    """Schematic of the network: the reservoir feeds a main pipe, each area hangs off it.

    Circle size = estimated extra water; colour + label = what to do. It is a diagram
    of the simulated network, not a geographic map.
    """
    first = max(volumes, key=lambda z: volumes[z]) if volumes else None
    per_row = max(1, min(len(zones), 6))
    top = max(volumes.values(), default=0.0) or 1.0
    fig = go.Figure()
    main_y = 0.55
    rows = (len(zones) - 1) // per_row + 1
    # pipes: reservoir -> main -> a branch down to each area
    fig.add_trace(
        go.Scatter(
            x=[0, per_row],
            y=[main_y, main_y],
            mode="lines",
            line={"color": "#2B4A7A", "width": 6},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    for i in range(len(zones)):
        x, y = i % per_row + 1, -(i // per_row) * 1.6
        fig.add_trace(
            go.Scatter(
                x=[x, x],
                y=[main_y, y],
                mode="lines",
                line={"color": "#2B4A7A", "width": 3},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    fig.add_trace(
        go.Scatter(
            x=[0],
            y=[main_y],
            mode="markers+text",
            marker={
                "symbol": "square",
                "size": 26,
                "color": COLORS["measured_flow"],
                "line": {"color": "#0A1220", "width": 2},
            },
            text=["Reservoir"],
            textposition="top center",
            textfont={"color": "#A8C0D8", "size": 13},
            hovertemplate="Reservoir: water enters the network here<extra></extra>",
            showlegend=False,
        )
    )
    for status, colour in VISIT_STATUS.items():
        members = [z for z in zones if _visit_status(z, volumes, first) == status]
        if not members:
            continue
        idx = [zones.index(z) for z in members]
        sizes = [26 + 40 * (volumes.get(z, 0.0) / top) ** 0.5 for z in members]
        labels = []
        hovers = []
        for z in members:
            if z in volumes:
                amount, words = _short_water(float(volumes[z]))
                n = int(counts.get(z, 0))
                labels.append(f"<b>{z}</b><br>{amount} {words}")
                hovers.append(
                    f"<b>{z}</b> · {status}<br>{n} warning{'s' if n != 1 else ''}<br>"
                    f"{_plain_water(float(volumes[z]))} extra water (estimate)"
                )
            else:
                labels.append(f"<b>{z}</b><br>no warnings")
                hovers.append(f"<b>{z}</b> · {status}<br>Nothing unusual found")
        fig.add_trace(
            go.Scatter(
                x=[i % per_row + 1 for i in idx],
                y=[-(i // per_row) * 1.6 for i in idx],
                mode="markers+text",
                name=status,
                marker={"size": sizes, "color": colour, "line": {"color": "#0A1220", "width": 2}},
                text=labels,
                textposition="bottom center",
                textfont={"color": "#E6EDF7", "size": 13},
                hovertext=hovers,
                hovertemplate="%{hovertext}<extra></extra>",
            )
        )
    style_fig(fig, 170 + 150 * rows, legend=True)
    fig.update_layout(legend={"y": 1.12, "x": 0.5, "xanchor": "center", "orientation": "h"})
    fig.update_xaxes(visible=False, range=[-0.6, per_row + 0.6])
    fig.update_yaxes(visible=False, range=[-(rows - 1) * 1.6 - 1.1, main_y + 0.6])
    return fig


def zone_bar_figure(zones: list[str], volumes: dict[str, float]) -> go.Figure:
    """Extra water per area, biggest at the top, with the amount written on each bar."""
    first = max(volumes, key=lambda z: volumes[z]) if volumes else None
    ordered = sorted(zones, key=lambda z: volumes.get(z, 0.0))  # plotly draws bottom-up
    values = [volumes.get(z, 0.0) for z in ordered]
    texts = []
    for z in ordered:
        if z in volumes:
            amount, words = _short_water(float(volumes[z]))
            texts.append(f"{amount} {words}")
        else:
            texts.append("no warnings")
    fig = go.Figure(
        go.Bar(
            x=values,
            y=ordered,
            orientation="h",
            marker={
                "color": [VISIT_STATUS[_visit_status(z, volumes, first)] for z in ordered],
                "line": {"width": 0},
                "cornerradius": 4,
            },
            text=texts,
            textposition="outside",
            textfont={"color": "#E6EDF7"},
            cliponaxis=False,
            hovertemplate="%{y}: %{text}<extra></extra>",
        )
    )
    style_fig(fig, 90 + 46 * len(zones))
    fig.update_layout(bargap=0.4, margin={"l": 6, "r": 130, "t": 10, "b": 6})
    fig.update_xaxes(visible=False, range=[0, (max(values, default=0) or 1) * 1.05])
    fig.update_yaxes(showgrid=False)
    return fig


def heat_calendar_figure(scored_frame: pd.DataFrame, pred: str) -> go.Figure:
    """Area × day: how far above normal the inflow was, with the days that got a warning marked."""
    on = scored_frame[~scored_frame["supply_off"]]
    day = on["timestamp"].dt.normalize()
    daily = on.groupby(["zone", day])[["flow_index", "expected_flow"]].sum()
    above = (daily["flow_index"] / daily["expected_flow"].where(daily["expected_flow"] > 0) - 1) * 100
    grid = above.clip(lower=0).unstack("timestamp").sort_index(ascending=False)
    zmax = max(10.0, float(above.clip(lower=0).quantile(0.98) or 0))
    fig = go.Figure(
        go.Heatmap(
            z=grid.values,
            x=grid.columns,
            y=grid.index,
            colorscale=HEAT_SCALE,
            zmin=0,
            zmax=zmax,
            xgap=2,
            ygap=2,
            colorbar={"title": {"text": "% above<br>normal", "side": "top"}, "thickness": 12, "len": 0.9},
            hovertemplate="%{y}, %{x|%a %d %b}: %{z:.0f}% above normal<extra></extra>",
        )
    )
    warned = scored_frame[scored_frame[pred] == 1]
    if len(warned):
        marks = warned.assign(day=warned["timestamp"].dt.normalize())[["zone", "day"]].drop_duplicates()
        fig.add_trace(
            go.Scatter(
                x=marks["day"],
                y=marks["zone"],
                mode="markers",
                name="day with a warning",
                marker={
                    "symbol": "circle",
                    "size": 7,
                    "color": COLORS["flagged"],
                    "line": {"color": "#0A1220", "width": 1.5},
                },
                hovertemplate="%{y}, %{x|%a %d %b}: warning<extra></extra>",
            )
        )
    style_fig(fig, 110 + 40 * grid.shape[0], legend=True)
    fig.update_layout(legend={"y": -0.12})
    fig.update_xaxes(tickformat="%d %b")
    fig.update_yaxes(showgrid=False, categoryorder="array", categoryarray=list(grid.index))
    return fig


def warning_timeline_figure(view: pd.DataFrame, labelled: bool) -> go.Figure:
    """Each warning as a bar from when it started to when it ended, one row per area."""
    frame = view.assign(finish=pd.to_datetime(view["end"]) + pd.Timedelta(hours=1))
    if labelled:
        frame["kind"] = frame["matches_injected_leak"].map(
            lambda m: "False warning" if m == "no (false alarm)" else "Matched a test leak"
        )
        colours = {"Matched a test leak": COLORS["measured_flow"], "False warning": COLORS["usual"]}
    else:
        frame["kind"] = "Warning"
        colours = {"Warning": COLORS["measured_flow"]}
    fig = go.Figure()
    for kind, colour in colours.items():
        part = frame[frame["kind"] == kind]
        if part.empty:
            continue
        fig.add_trace(
            go.Bar(
                base=part["start"],
                x=(part["finish"] - pd.to_datetime(part["start"])).dt.total_seconds() * 1000,
                y=part["zone"],
                orientation="h",
                name=kind,
                marker={"color": colour, "line": {"color": "#0A1220", "width": 1}},
                customdata=part[["hours", vol_col]].to_numpy(),
                hovertemplate="%{y}: from %{base|%a %d %b %H:%M}, %{customdata[0]} h, "
                "about %{customdata[1]:,.0f} " + volume_unit + " extra<extra>" + kind + "</extra>",
            )
        )
    zones_shown = sorted(frame["zone"].unique(), reverse=True)
    style_fig(fig, 110 + 38 * len(zones_shown), legend=len(colours) > 1)
    fig.update_layout(barmode="overlay", bargap=0.35)
    fig.update_xaxes(type="date", tickformat="%d %b", showgrid=True, gridcolor="rgba(148,163,184,0.12)")
    fig.update_yaxes(showgrid=False, categoryorder="array", categoryarray=zones_shown)
    return fig


@st.cache_data(show_spinner=False)
def _zone_map(points: bytes | str, shapes: bytes | str | None, illustrative: bool) -> ZoneMap:
    return load_zone_map(points, shapes, illustrative=illustrative)


def resolve_zone_map() -> tuple[ZoneMap | None, str]:
    """Uploaded positions first, then the illustrative ones for built-in data. Returns (map, problem)."""
    try:
        if loc_points is not None:
            shapes = loc_shapes.getvalue() if loc_shapes is not None else None
            return _zone_map(loc_points.getvalue(), shapes, False), ""
        if choice != UPLOAD and config.ZONE_LOCATIONS_CSV.exists():
            shapes_path = config.ZONE_BOUNDARIES_GEOJSON
            return (
                _zone_map(
                    str(config.ZONE_LOCATIONS_CSV), str(shapes_path) if shapes_path.exists() else None, True
                ),
                "",
            )
    except DataError as exc:
        return None, str(exc)
    return None, ""


def _map_zoom(lat: pd.Series, lon: pd.Series) -> float:
    """A zoom level that fits every point, with some room around them."""
    span = max(float(lat.max() - lat.min()), float(lon.max() - lon.min()), 0.005) * 1.8
    return float(min(15.0, max(3.0, math.log2(360 / span))))


def zone_real_map_figure(
    zone_map: ZoneMap, zones: list[str], volumes: dict[str, float], counts: dict[str, int]
) -> go.Figure:
    """Areas on a real background map: circle size = extra water, colour + word = what to do."""
    first = max(volumes, key=lambda z: volumes[z]) if volumes else None
    points, _missing = zone_map.for_zones(zones)
    top = max(volumes.values(), default=0.0) or 1.0
    fig = go.Figure()
    if zone_map.boundaries is not None:
        for status, colour in VISIT_STATUS.items():
            ids = [z for z in zones if _visit_status(z, volumes, first) == status]
            shapes = [f for f in zone_map.boundaries["features"] if str(f["id"]) in ids]
            if not shapes:
                continue
            fig.add_trace(
                go.Choroplethmap(
                    geojson={"type": "FeatureCollection", "features": shapes},
                    locations=[str(f["id"]) for f in shapes],
                    z=[1] * len(shapes),
                    colorscale=[[0, colour], [1, colour]],
                    showscale=False,
                    marker={"opacity": 0.28, "line": {"color": colour, "width": 2}},
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
    for status, colour in VISIT_STATUS.items():
        part = points[[_visit_status(z, volumes, first) == status for z in points["zone"]]]
        if part.empty:
            continue
        labels, hovers = [], []
        for z, name in zip(part["zone"], part["name"], strict=True):
            if z in volumes:
                amount, words = _short_water(float(volumes[z]))
                n = int(counts.get(z, 0))
                labels.append(z)
                hovers.append(
                    f"<b>{name}</b> · {status}<br>{n} warning{'s' if n != 1 else ''}<br>"
                    f"{_plain_water(float(volumes[z]))} extra water (estimate)"
                )
            else:
                labels.append(z)
                hovers.append(f"<b>{name}</b> · {status}<br>Nothing unusual found")
        fig.add_trace(
            go.Scattermap(
                lat=part["latitude"],
                lon=part["longitude"],
                mode="markers+text",
                name=status,
                marker={
                    "size": [16 + 34 * (volumes.get(z, 0.0) / top) ** 0.5 for z in part["zone"]],
                    "color": colour,
                    "opacity": 0.95,
                },
                text=labels,
                textposition="bottom center",
                textfont={"color": "#FFFFFF", "size": 13},
                hovertext=hovers,
                hovertemplate="%{hovertext}<extra></extra>",
            )
        )
    lat, lon = points["latitude"], points["longitude"]
    style_fig(fig, 460, legend=True)
    fig.update_layout(
        map={
            "style": "carto-darkmatter",
            "center": {"lat": float(lat.mean()), "lon": float(lon.mean())},
            "zoom": _map_zoom(lat, lon),
        },
        legend={
            "y": 0.99,
            "x": 0.01,
            "xanchor": "left",
            "orientation": "v",
            "bgcolor": "rgba(10,18,32,0.75)",
        },
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
    )
    return fig


def _plain_ai_answer(table: pd.DataFrame) -> str:
    """The AI-vs-simple-check result in everyday words, from the same numbers as the headline."""
    by = table.set_index("method")
    if "Isolation Forest" not in by.index or "Flow + pressure rule" not in by.index:
        return "There are not enough results in this window to compare the AI with the simple check."
    ai, rule = by.loc["Isolation Forest"], by.loc["Flow + pressure rule"]
    a, r, total = int(ai["events_detected"]), int(rule["events_detected"]), int(ai["events_total"])
    gap = float(ai["false_alarms_per_zone_week"]) - float(rule["false_alarms_per_zone_week"])
    fewer_false, more_false = gap < -0.05, gap > 0.05
    text = (
        f"The AI found **{a} of {total}** test leaks. The simple check (*is more water going in "
        f"and is the pressure dropping?*) found **{r}**. "
    )
    if fewer_false:
        text += "The AI also gave **fewer** false warnings. "
    elif more_false:
        text += "The AI also gave **more** false warnings (warnings when nothing was wrong). "
    else:
        text += "Both gave about the same number of false warnings. "
    if a >= r and not more_false and (a > r or fewer_false):
        text += "**So on this data, the AI did better.**"
    elif a <= r and not fewer_false and (a < r or more_false):
        text += "**So on this data, the simple check did as well or better.**"
    elif a == r and not fewer_false and not more_false:
        text += "**So on this data, they did about the same.**"
    else:
        text += "**So each one is better at one thing.**"
    if "could be chance" in ai_vs_rule_headline(table):
        text += " The difference is small enough that it could be luck."
    return text


GLOSSARY = """
- **Area (zone)**: one part of the water network. A meter where water enters the area measures how much
  flows in every hour.
- **Normal amount**: how much water usually flows into that area at that hour, on a weekday or a weekend.
  AquaWatch learns it from earlier weeks.
- **Warning**: hours close together when more water flowed in than normal. A warning means *go and
  check*, not *there is definitely a leak*.
- **Extra water**: how much more water flowed in than normal during a warning. It is an estimate.
- **False warning**: a warning when there was no leak. Fewer is better.
- **Test leaks**: pretend leaks added to the simulated data so AquaWatch's answers can be marked. It never
  sees them while it learns.
- **Pressure**: how hard the water pushes in the pipes. A leak often makes it drop a little.
- **AI**: a computer method that learns what normal looks like and spots hours that do not fit. The
  **simple check** is a fixed rule. The AI has to beat it to be worth using.
- **1 m³** (cubic metre) = 1,000 litres.
"""

STEPS = [
    (
        ":material/speed:",
        "1. Measure",
        "A meter counts how much water flows into each area of the network, every hour.",
    ),
    (
        ":material/insights:",
        "2. Compare",
        "AquaWatch learns the normal amount for each area, hour and day, "
        "and compares every new hour with it.",
    ),
    (
        ":material/flag:",
        "3. Flag",
        "If much more water goes in than normal, something may be leaking, so the "
        "area is flagged for a crew to check.",
    ),
]

# ---------------------------------------------------------------- overview
with tab_overview:
    if len(incidents):
        by_zone = (
            incidents.groupby("zone")
            .agg(incidents=("priority", "size"), volume=(vol_col, "sum"))
            .reset_index()
            .sort_values("volume", ascending=False)
        )
        top = by_zone.iloc[0]
        top_pools = _pools(float(top["volume"]))
        headline = (
            f"In {test_days} days, AquaWatch raised **{len(incidents)} warnings** in "
            f"**{by_zone['zone'].nunique()} of {n_zones} areas**. **Check {top['zone']} first**: about "
            f"**{_plain_water(float(top['volume']))}** more water went in than normal"
            + (f" ({top_pools})." if top_pools else ".")
        )
    else:
        by_zone = pd.DataFrame(columns=["zone", "incidents", "volume"])
        headline = f"In {test_days} days, nothing unusual was found. No area needs a visit."

    total_volume = float(incidents[vol_col].sum()) if len(incidents) else 0.0
    supplied = scored[~scored["supply_off"]]
    recent = int((incidents["start"] >= test_end - pd.Timedelta(days=7)).sum()) if len(incidents) else 0

    # ---- hero: what happened, in one sentence, plus four numbers anyone can read
    with st.container(key="hero"):
        st.markdown(f"##### :material/calendar_month: {test_start:%d %b} – {test_end:%d %b %Y}")
        st.markdown(f"### {headline}")
        st.space("medium")
        if volume_unit == "m³" and total_volume * 1000 >= 1_000_000:
            water_label, water_value = "Extra litres", f"{total_volume / 1000:,.1f}M"
        elif volume_unit == "m³":
            water_label, water_value = "Extra litres", f"{total_volume * 1000:,.0f}"
        else:
            water_label, water_value = f"Extra water, {volume_unit}", f"{total_volume:,.0f}"
        # Fixed 2×2: four skinny columns crush labels; wrap:True stacked to one column in the IDE pane.
        top = st.columns(2, gap="medium")
        top[0].metric(
            "Areas watched",
            n_zones,
            delta="each has a meter",
            delta_color="off",
            delta_arrow="off",
            help="The network is split into areas (zones). A meter where water enters each area measures "
            "how much flows in every hour.",
        )
        top[1].metric(
            "Warnings to check",
            len(incidents),
            delta=f"{recent} in the last week",
            delta_color="off",
            delta_arrow="off",
            help="A warning is a time when more water than normal flowed into an area. It means go and "
            "check, not that a leak is confirmed.",
        )
        st.space("small")
        bottom = st.columns(2, gap="medium")
        bottom[0].metric(
            water_label,
            water_value,
            delta=_pools(total_volume).replace("about", "≈").replace(" Olympic swimming", "")
            or "an estimate",
            delta_color="off",
            delta_arrow="off",
            help="How much more water flowed in than normal during all the warnings, added up. "
            "It is an estimate, not a measured loss. An Olympic pool holds about 2.5 million litres.",
        )
        bottom[1].metric(
            "Test leaks found",
            f"{stats['events_detected']} of {stats['events_total']}" if has_labels else "n/a",
            delta=(
                f"{stats['false_alarms_per_zone_week']:.1f} false a week"
                if has_labels
                else "no test leaks in this data"
            ),
            delta_color="off",
            delta_arrow="off",
            help="Pretend leaks were added to the simulated data to test AquaWatch. This shows how many it "
            "found, and how often an area got a warning when nothing was wrong (per area, per week; lower "
            "is better).",
        )
    st.space("small")

    # ---- how it works, in three steps
    for col, (icon, title, text) in zip(st.columns(3, gap="medium"), STEPS, strict=True):
        with col, st.container(key=f"card_step_{title[0]}", height="stretch"):
            st.markdown(f"**{icon} {title}**")
            st.caption(text)

    # ---- which areas need a visit: a schematic map and a ranked bar
    st.space("small")
    volumes = {str(z): float(v) for z, v in zip(by_zone["zone"], by_zone["volume"], strict=True)}
    counts = {str(z): int(c) for z, c in zip(by_zone["zone"], by_zone["incidents"], strict=True)}
    zone_list = sorted(str(z) for z in scored["zone"].unique())
    map_col, rank_col = st.columns([3, 2], gap="medium")
    with map_col, st.container(key="card_map", height="stretch"):
        zone_map, map_problem = resolve_zone_map()
        placed, unplaced = zone_map.for_zones(zone_list) if zone_map is not None else (pd.DataFrame(), [])
        views = ["Map", "Network diagram"] if len(placed) else ["Network diagram"]
        head_col, pick_col = st.columns([3, 2], vertical_alignment="bottom")
        with head_col:
            card_header(
                "Which areas need a visit?",
                "Bigger circle = more extra water went in. Red: go first. Amber: check soon. "
                "Green: looks normal.",
            )
        view_pick = (
            pick_col.segmented_control(
                "View", views, default=views[0], key="zone_view", label_visibility="collapsed"
            )
            or views[0]
        )
        if view_pick == "Map" and zone_map is not None:
            st.plotly_chart(
                zone_real_map_figure(zone_map, zone_list, volumes, counts),
                width="stretch",
                config={**PLOT_CONFIG, "scrollZoom": True},
            )
            if zone_map.illustrative:
                st.caption(
                    ":material/info: **Made-up positions.** The simulated areas are not real places, so "
                    "they are drawn near Kingston only to show how the map works. They are not NWC zones. "
                    "Add your own positions under *Map positions* in the sidebar."
                )
            notes = list(zone_map.notes)
            if unplaced:
                notes.append(f"No position for: {', '.join(unplaced)} (see the network diagram).")
            for note in notes:
                st.caption(f":material/warning: {note}")
            st.caption(
                "The background map loads from the internet; offline, the areas still show on a "
                "plain background."
            )
        else:
            st.plotly_chart(zone_map_figure(zone_list, volumes, counts), width="stretch", config=PLOT_CONFIG)
            st.caption(
                "A diagram of how water reaches each area, not a street map."
                + (
                    ""
                    if len(placed)
                    else " Add zone positions under *Map positions* in the sidebar to see a real map."
                )
            )
        if map_problem:
            st.warning(f"The map positions could not be used: {map_problem}", icon=":material/map:")
    with rank_col, st.container(key="card_rank", height="stretch"):
        card_header("Extra water by area", "Estimated extra water during warnings, biggest first.")
        st.plotly_chart(zone_bar_figure(zone_list, volumes), width="stretch", config=PLOT_CONFIG)

    # ---- when and where: one row per area, one square per day
    with st.container(key="card_heat"):
        card_header(
            "When and where was more water going in?",
            "Each square is one area on one day. Brighter = further above the normal amount. "
            "Red dots: days with a warning.",
        )
        st.plotly_chart(heat_calendar_figure(scored, pred_col), width="stretch", config=PLOT_CONFIG)

    all_zones_list = sorted(scored["zone"].unique())
    prio = priority_brief(
        by_zone,
        all_zones=all_zones_list,
        volume_unit=volume_unit,
        volume_col="volume",
        count_col="incidents",
    )
    inv = investigation_brief(
        incidents,
        by_zone,
        method=detector,
        scored=scored,
        top_n=5,
        volume_unit=volume_unit,
        volume_col=vol_col,
        all_zones=all_zones_list,
        pressure_unit=pressure_unit,
    )
    with st.expander("Investigation brief in words (visit order + why reported)", expanded=False):
        st.markdown(f"**Who goes first:** {prio}")
        st.markdown(inv)
    prio_key = f"explain_priority_{choice}_{detector}_{test_start}_{test_end}"
    inv_key = f"explain_investigation_{choice}_{detector}_{test_start}_{test_end}"
    if assistant.has_key():
        btn_col, inv_col = st.columns(2, gap="small")
        with btn_col:
            if st.button(
                "Explain priority with AI",
                key="btn_explain_priority",
                help="Rewrites the visit-order brief using Grok + project docs (read-only facts).",
            ):
                with st.spinner("Rewriting priority…"):
                    reply = assistant.explain(
                        prio,
                        context=_chat_context(),
                        kind="priority",
                    )
                st.session_state[prio_key] = reply
        with inv_col:
            if st.button(
                "Investigation brief with AI",
                key="btn_explain_investigation",
                help="Rewrites visit order plus why top warnings were reported (Grok + docs; "
                "does not create new alarms).",
            ):
                with st.spinner("Writing investigation brief…"):
                    reply = assistant.explain(
                        inv,
                        context=_chat_context(),
                        kind="investigation",
                    )
                st.session_state[inv_key] = reply
        cached_prio = st.session_state.get(prio_key)
        if cached_prio is not None:
            (st.markdown if cached_prio.ok else st.warning)(cached_prio.text)
        cached_inv = st.session_state.get(inv_key)
        if cached_inv is not None:
            (st.markdown if cached_inv.ok else st.warning)(cached_inv.text)
    else:
        st.caption(
            "Optional AI rewrite of the priority list or investigation brief needs GROK_API_KEY "
            "in .env (see Ask AquaWatch). The plain briefs above always work offline."
        )

    # ---- the water chart and how well it finds leaks
    st.space("small")
    zones_all = sorted(scored["zone"].unique())
    flow_col, gauge_col = st.columns([2, 1], gap="medium")
    with flow_col, st.container(key="card_flow", height="stretch"):
        header_slot = st.container()
        zone_pick = st.segmented_control(
            "Area",
            ["All areas", *zones_all] if len(zones_all) <= 6 else ["All areas"],
            default="All areas",
            key="flow_zone",
            label_visibility="collapsed",
        )
        zone_pick = zone_pick or "All areas"
        part = supplied if zone_pick == "All areas" else supplied[supplied["zone"] == zone_pick]
        daily = (
            part.set_index("timestamp")[["flow_index", "expected_flow"]]
            .resample("D")
            .sum(min_count=1)
            .dropna(how="all")
        )
        flagged = scored[
            (scored[pred_col] == 1) & ((zone_pick == "All areas") | (scored["zone"] == zone_pick))
        ]
        flagged_per_day = flagged.set_index("timestamp").resample("D").size()
        flagged_days = daily.loc[daily.index.isin(flagged_per_day[flagged_per_day > 0].index)]
        # Million litres a day reads better than m³ for most people (1 m³ = 1,000 litres).
        scale, unit_words = (1 / 1000, "million litres") if volume_unit == "m³" else (1.0, volume_unit)
        with header_slot:
            card_header(
                "Is more water going in than normal?"
                + ("" if zone_pick == "All areas" else f" · {zone_pick}"),
                "Blue: water that went in each day. Grey dotted line: the normal amount. "
                "When blue rises above grey, extra water may be leaking. Red dots: days with a warning.",
            )
        flow_fig = go.Figure()
        flow_fig.add_trace(
            go.Scatter(
                x=daily.index,
                y=daily["flow_index"] * scale,
                name="water that went in",
                mode="lines",
                line={"color": COLORS["measured_flow"], "width": 3, "shape": "spline"},
                fill="tozeroy",
                fillcolor="rgba(59,130,246,0.18)",
                hovertemplate="%{x|%a %d %b}: %{y:,.2f} " + unit_words + "<extra>went in</extra>",
            )
        )
        flow_fig.add_trace(
            go.Scatter(
                x=daily.index,
                y=daily["expected_flow"] * scale,
                name="normal amount",
                mode="lines",
                line={"color": COLORS["usual"], "width": 2, "dash": "dot", "shape": "spline"},
                hovertemplate="%{x|%a %d %b}: %{y:,.2f} " + unit_words + "<extra>normal</extra>",
            )
        )
        flow_fig.add_trace(
            go.Scatter(
                x=flagged_days.index,
                y=flagged_days["flow_index"] * scale,
                name="day with a warning",
                mode="markers",
                marker={"color": COLORS["flagged"], "size": 8, "line": {"color": "#0A1220", "width": 1.5}},
                hovertemplate="%{x|%a %d %b}: warning<extra></extra>",
            )
        )
        low = float(daily[["flow_index", "expected_flow"]].min().min()) * scale
        high = float(daily[["flow_index", "expected_flow"]].max().max()) * scale
        pad = (high - low) * 0.25 or 1.0
        style_fig(flow_fig, 320, legend=True)
        flow_fig.update_yaxes(range=[max(low - pad, 0), high + pad], title=f"{unit_words} a day")
        st.plotly_chart(flow_fig, width="stretch", config=PLOT_CONFIG)

    with gauge_col, st.container(key="card_gauge", height="stretch"):
        if has_labels:
            caught, total_events = int(stats["events_detected"]), int(stats["events_total"])
            card_header("How good is it at finding leaks?")
            parts = [
                ("found", caught, COLORS["measured_flow"]),
                ("missed", total_events - caught, COLORS["muted_bar"]),
            ]
            centre, centre_note = f"{caught}/{total_events}", "test leaks found"
        else:
            flagged_zones = int(by_zone["zone"].nunique())
            card_header("Areas with a warning")
            parts = [
                ("flagged", flagged_zones, COLORS["measured_flow"]),
                ("quiet", n_zones - flagged_zones, COLORS["muted_bar"]),
            ]
            centre, centre_note = f"{flagged_zones}/{n_zones}", "areas flagged"
        shown_total = sum(v for _, v, _ in parts) or 1
        gauge = go.Figure(
            go.Pie(
                values=[v for _, v, _ in parts] + [shown_total],
                labels=[n for n, _, _ in parts] + [""],
                marker={"colors": [c for _, _, c in parts] + ["rgba(0,0,0,0)"], "line": {"width": 0}},
                hole=0.72,
                rotation=270,
                direction="clockwise",
                sort=False,
                textinfo="none",
                hoverinfo="skip",
                showlegend=False,
            )
        )
        gauge.add_annotation(
            text=f"<b>{centre}</b><br><span style='font-size:13px;color:#8FA3BF'>{centre_note}</span>",
            x=0.5,
            y=0.56,
            showarrow=False,
            font={"size": 30, "color": "#FFFFFF"},
        )
        style_fig(gauge, 210)
        gauge.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0})
        st.plotly_chart(gauge, width="stretch", config=PLOT_CONFIG)
        if has_labels:
            real = stats["alarm_episodes"] - stats["false_episodes"]
            st.markdown(
                f"To test it, **{total_events} pretend leaks** were hidden in this simulated data. "
                f"AquaWatch found **{caught}**, usually about "
                f"**{stats['median_hours_to_detect']:.0f} hours** after each one started. "
                f"**{real} of its {stats['alarm_episodes']}** warnings were real leaks."
            )
            st.caption(
                "It never saw where the pretend leaks were while it learned; they are only used to mark it."
            )
        else:
            st.caption("This data has no test leaks, so AquaWatch cannot say how many warnings were right.")

    # ---- the honest AI answer, in plain words
    st.space("small")
    with st.container(key="card_verdict"):
        if has_labels and comparison is not None:
            card_header("Is the AI better than a simple check?")
            st.markdown(_plain_ai_answer(comparison))
            st.caption("Every method is compared side by side in the *How well it works* tab.")
        else:
            card_header("Is the AI better than a simple check?")
            st.markdown(
                "This data has no test leaks, so there is no answer key to mark the AI or the simple check. "
                "The warnings can still be checked."
            )

    # ---- detail for water engineers, out of the way
    st.space("small")
    with st.expander("More charts for water engineers", icon=":material/monitoring:"):
        week_col, day_col = st.columns(2, gap="medium")
        with week_col, st.container(key="card_weeks", height="stretch"):
            weekly = (
                supplied.set_index("timestamp")
                .groupby("zone")["flow_index"]
                .resample("W-MON", label="left", closed="left")
                .sum()
                .reset_index()
            )
            # Part weeks at either end of the window would look like a sudden drop, so show full weeks.
            days = pd.Series(1, index=supplied["timestamp"].dt.normalize().drop_duplicates())
            days_per_week = days.resample("W-MON", label="left", closed="left").size()
            full_weeks = days_per_week[days_per_week == 7].index
            if len(full_weeks):
                weekly = weekly[weekly["timestamp"].isin(full_weeks)]
            week_totals = weekly.groupby("timestamp")["flow_index"].sum()
            card_header(
                "Water by zone, week by week",
                "Each bar is one full week's inflow; the colours split it by zone.",
                big=f"{week_totals.mean():,.0f} {volume_unit}",
                big_note="a week on average",
            )
            week_fig = go.Figure()
            for i, zone in enumerate(zones_all):
                zw = weekly[weekly["zone"] == zone]
                week_fig.add_trace(
                    go.Bar(
                        x=zw["timestamp"],
                        y=zw["flow_index"],
                        name=zone,
                        marker={"color": ZONE_COLORS[i % len(ZONE_COLORS)], "line": {"width": 0}},
                        hovertemplate=zone
                        + ", week of %{x|%d %b}: %{y:,.0f} "
                        + volume_unit
                        + "<extra></extra>",
                    )
                )
            style_fig(week_fig, 300, legend=True)
            week_fig.update_layout(barmode="stack", bargap=0.45, legend={"traceorder": "normal"})
            week_fig.update_xaxes(tickformat="%d %b")
            st.plotly_chart(week_fig, width="stretch", config=PLOT_CONFIG)

        with day_col, st.container(key="card_day", height="stretch"):
            per_hour = supplied.groupby(["timestamp"])["flow_index"].sum().reset_index()
            per_hour = per_hour.groupby(per_hour["timestamp"].dt.hour)["flow_index"].mean()
            night = per_hour.index.isin([2, 3, 4])
            card_header(
                "A typical day",
                "Average network inflow for each hour. Night hours (02:00–04:00) are highlighted: use is "
                "lowest then, so leaks stand out most.",
                big=f"{per_hour[night].mean():,.0f} {flow_unit}",
                big_note="night flow",
            )
            day_fig = go.Figure(
                go.Bar(
                    x=[f"{h:02d}" for h in per_hour.index],
                    y=per_hour.values,
                    marker={
                        "color": [COLORS["accent"] if n else COLORS["muted_bar"] for n in night],
                        "line": {"width": 0},
                    },
                    hovertemplate="%{x}:00 — %{y:,.0f} " + flow_unit + "<extra></extra>",
                )
            )
            style_fig(day_fig, 300)
            day_fig.update_layout(bargap=0.3)
            day_fig.update_xaxes(
                title="hour of the day", tickmode="array", tickvals=[f"{h:02d}" for h in range(0, 24, 3)]
            )
            st.plotly_chart(day_fig, width="stretch", config=PLOT_CONFIG)

        if has_labels and comparison is not None:
            st.caption(f"In the method's own terms: {ai_vs_rule_headline(comparison)}")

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
            st.markdown("**Supply hours**  ·  cuts, and the refill hours after them, never raise leak alarms")
            st.dataframe(
                supply_hours,
                hide_index=True,
                width="stretch",
                column_config={
                    "zone": "Zone",
                    "supply_hours": st.column_config.NumberColumn("Hours with supply"),
                    "cut_hours": st.column_config.NumberColumn("Hours cut off"),
                    "refill_hours": st.column_config.NumberColumn("Refill hours"),
                    "share_supplied": st.column_config.ProgressColumn(
                        "Share of time supplied", format="percent", min_value=0, max_value=1
                    ),
                },
            )
        st.caption(
            f"Learned the usual pattern from {train_rows:,} readings before {cutoff}; scored "
            f"{len(scored):,} readings from then on. Usual levels are looked up by zone, hour and "
            f"{'weekday/weekend' if cfg.profile.by == 'day_type' else cfg.profile.by}. "
            f"Settings fingerprint {cfg.fingerprint()}."
        )

    with st.expander("What the words mean", icon=":material/menu_book:"):
        st.markdown(GLOSSARY)

# ---------------------------------------------------------------- try it (before-and-after)
with tab_try:
    st.subheader("Pretend there is a leak: does AquaWatch notice?", icon=":material/science:")
    st.markdown(
        "Choose an area, when the leak starts and how big it is. AquaWatch adds that extra water to a "
        "**copy** of the readings and checks them, just as it would on a normal day. The real readings "
        "are not changed, and AquaWatch does not relearn anything."
    )
    if choice == UPLOAD or settings.get("path") is None:
        st.info(
            "Choose one of the built-in sets of readings in the sidebar to try this.",
            icon=":material/info:",
        )
    else:
        zones = sorted(scored["zone"].unique())
        controls = st.container(key="card_controls")
        c1, c2, c3 = controls.columns(3)
        inj_zone = c1.selectbox("Area", zones, key="try_zone")
        inj_start = c2.date_input(
            "Leak starts on",
            value=test_start.date(),
            min_value=test_start.date(),
            max_value=test_end.date(),
            key="try_start_date",
        )
        inj_hour = c3.number_input("At hour (0–23)", min_value=0, max_value=23, value=6, key="try_hour")
        c4, c5, c6 = controls.columns(3, vertical_alignment="bottom")
        inj_pct = c4.slider(
            "Leak size (extra water, % of normal)",
            3,
            30,
            10,
            format="%d%%",
            key="try_pct",
            help="10% means the leak adds one tenth more water than this area normally uses.",
        )
        inj_hours = c5.slider("How long it lasts (hours)", 6, 72, 24, key="try_hours")
        inj_pressure = c6.checkbox(
            "Also lower the pressure",
            value=True,
            help="Real leaks usually make the water pressure drop a little. "
            f"Pressure is reduced by about {PRESSURE_DROP_SCALE:.0%} × leak fraction "
            "of the measured reading (simple orifice-style assumption, not a hydraulic calibration).",
        )
        run_inject = controls.button(
            "Add the leak and check", type="primary", icon=":material/play_arrow:", width="stretch"
        )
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
            # The unchanged window's scores are cached (and warmed at the end of the page),
            # so a click only has to score the injected copy.
            before, _ = _score_live(str(path), data_sha, cutoff, fingerprint)
            after = score_with(fitted, after_test)
            window_args = {"zone": inj_zone, "start": start_ts, "hours": int(inj_hours)}
            result = compare_inject(before, after, column=pred_col, **window_args)
            flagged, hours_to = result.flagged, result.hours_to_first_new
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
            before_col, after_col = st.columns(2, gap="medium")
            with before_col.container(key="card_before", height="stretch"):
                st.markdown("##### :material/history: Before the leak")
                st.markdown(
                    f"**{result.before_alarm_hours} of {int(inj_hours)}** hours in {inj_zone} already "
                    "had a warning over this time."
                )
                if result.before_alarm_hours:
                    st.caption(
                        "Those warnings were there before the pretend leak was added, so they do not count. "
                        "Try another start time for a cleaner test."
                    )
            with after_col.container(key="card_after", height="stretch"):
                st.markdown("##### :material/water_drop: After adding the leak")
                if flagged:
                    st.badge("Noticed", icon=":material/check_circle:", color="green")
                    st.markdown(
                        f"**Flagged for investigation**. AquaWatch raised a warning **{hours_to:.0f} hours** "
                        f"after the leak started ({result.new_alarm_hours} hours flagged in all)."
                    )
                    if len(match):
                        row = match.iloc[0]
                        st.markdown(f"**What AquaWatch saw:** {row['reason']}")
                        if vol_col in row:
                            st.markdown(f"**Extra water:** about {_plain_water(float(row[vol_col]))}.")
                else:
                    st.badge("Missed", icon=":material/visibility_off:", color="orange")
                    st.markdown(
                        "**Not flagged**. AquaWatch did not notice this leak. Very small leaks are hard to "
                        "spot, and that is an honest limit: try a bigger leak or let it last longer."
                    )
            others = [
                name
                for name, col in METHODS.items()
                if name != detector and compare_inject(before, after, column=col, **window_args).flagged
            ]
            st.caption(
                ":material/group: Other methods that noticed it too: " + ", ".join(others)
                if others
                else ":material/group: None of the other methods noticed it either."
            )

            chart_end = start_ts + pd.Timedelta(hours=max(inj_hours, 24) + 24)
            z = after[
                (after["zone"] == inj_zone)
                & after["timestamp"].between(start_ts - pd.Timedelta(days=1), chart_end)
            ].sort_values("timestamp")
            zb = before[
                (before["zone"] == inj_zone)
                & before["timestamp"].between(start_ts - pd.Timedelta(days=1), chart_end)
            ].sort_values("timestamp")
            fig = make_subplots(
                rows=2,
                cols=1,
                shared_xaxes=True,
                vertical_spacing=0.06,
                subplot_titles=(f"Water going in ({flow_unit})", f"Water pressure ({pressure_unit})"),
            )
            fig.add_trace(
                go.Scatter(
                    x=zb["timestamp"],
                    y=zb["flow_index"],
                    name="without the leak",
                    line={"color": COLORS["usual"], "dash": "dot"},
                ),
                row=1,
                col=1,
            )
            fig.add_trace(
                go.Scatter(
                    x=zb["timestamp"],
                    y=zb["pressure_index"],
                    name="pressure without the leak",
                    line={"color": COLORS["usual"], "dash": "dot"},
                    showlegend=False,
                ),
                row=2,
                col=1,
            )
            fig.add_trace(
                go.Scatter(
                    x=z["timestamp"],
                    y=z["flow_index"],
                    name="with the pretend leak",
                    line={"color": COLORS["measured_flow"]},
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
                    name="hour with a warning",
                    marker={"color": COLORS["flagged"], "size": 7},
                ),
                row=1,
                col=1,
            )
            fig.add_trace(
                go.Scatter(
                    x=z["timestamp"],
                    y=z["pressure_index"],
                    name="pressure with the leak",
                    line={"color": COLORS["measured_pressure"]},
                ),
                row=2,
                col=1,
            )
            fig.add_vrect(
                x0=start_ts,
                x1=start_ts + pd.Timedelta(hours=inj_hours),
                fillcolor=COLORS["flagged"],
                opacity=0.12,
                line_width=0,
                row="all",
                col=1,
            )
            fig.update_layout(
                font=CHART_FONT,
                height=480,
                margin={"l": 10, "r": 10, "t": 40, "b": 10},
                legend={"orientation": "h", "y": -0.18},
            )
            st.plotly_chart(fig, width="stretch", config=PLOT_CONFIG)
            st.caption(
                "Red band: when the pretend leak runs. Grey dotted line: the same area without it. "
                "Red dots: hours with a warning."
            )

# ---------------------------------------------------------------- alerts
with tab_alerts:
    st.subheader("Warnings to check", icon=":material/notifications:")
    st.caption(
        f"Biggest first, by how much extra water went in. Unusual hours in the same area less than "
        f"{cfg.app.incident_merge_hours} hours apart count as one warning. A warning means *go and check*, "
        "not *a leak is confirmed*."
    )
    if incidents.empty:
        st.success("No warnings in this period.", icon=":material/check_circle:")
    else:
        zone_names = sorted(incidents["zone"].unique())
        f1, f2 = st.columns([3, 2], vertical_alignment="bottom")
        if len(zone_names) <= 8:
            zones_sel = f1.pills("Show areas", zone_names, selection_mode="multi", key="incident_zones")
        else:
            zones_sel = f1.multiselect("Show areas", zone_names, key="incident_zones")
        hide_false = has_labels and f2.toggle(
            "Hide false warnings",
            value=False,
            help="Uses the test-leak answer key, which a real utility would not have.",
        )
        view = incidents if not zones_sel else incidents[incidents["zone"].isin(zones_sel)]
        if hide_false:
            view = view[view["matches_injected_leak"] != "no (false alarm)"]

        with st.container(key="card_timeline"):
            card_header(
                "When each warning happened",
                "One row per area. Each bar runs from when the warning started to when it ended."
                + (" Blue: matched a test leak. Grey: false warning." if has_labels else ""),
            )
            st.plotly_chart(warning_timeline_figure(view, has_labels), width="stretch", config=PLOT_CONFIG)

        friendly = view.assign(
            simulated_leak=view["matches_injected_leak"].map(
                lambda m: "No (false warning)" if m == "no (false alarm)" else f"Yes ({m})"
            )
        )
        columns = ["priority", "zone", "start", "hours", vol_col]
        if has_labels:
            columns.append("simulated_leak")
        columns.append("reason")
        top_volume = float(incidents[vol_col].max()) or 1.0
        picked = st.dataframe(
            friendly,
            hide_index=True,
            width="stretch",
            column_order=columns,
            on_select="rerun",
            selection_mode="single-row",
            key="incident_table",
            height=400,
            column_config={
                "priority": st.column_config.NumberColumn("#", width="small"),
                "zone": st.column_config.TextColumn("Area", width="small"),
                "start": st.column_config.DatetimeColumn("Started", format="ddd D MMM, HH:mm"),
                "hours": st.column_config.NumberColumn("Hours", width="small"),
                vol_col: st.column_config.ProgressColumn(
                    f"Extra water ({volume_unit})",
                    format="%.0f",
                    min_value=0,
                    max_value=top_volume,
                    help="1 m³ = 1,000 litres. An estimate, not a measured loss.",
                ),
                "reason": st.column_config.TextColumn("What AquaWatch saw", width="large"),
                "status": st.column_config.TextColumn("Status"),
                "simulated_leak": st.column_config.TextColumn(
                    "Was there a test leak?", help="From the test-leak answer key, used only for marking."
                ),
            },
        )
        rows = picked.selection.rows if picked is not None else []
        if rows:
            inc = friendly.iloc[rows[0]]
            with st.container(key="card_incident"):
                st.markdown(
                    f"##### :material/location_on: Warning #{int(inc['priority'])} in {inc['zone']}  ·  "
                    f"{pd.Timestamp(inc['start']):%a %d %b, %H:%M} for {int(inc['hours'])} h"
                )
                st.markdown(f"**What AquaWatch saw:** {inc['reason']}")
                st.markdown(
                    f"**Extra water:** about {_plain_water(float(inc[vol_col]))}  ·  "
                    f"**Status:** {inc['status']}"
                )
                st.markdown(f"**Next step:** {inc['next_step']}")
                local_inc = summarize_incident(inc, volume_unit=volume_unit, volume_col=vol_col)
                facts_inc = incident_facts(inc, method=detector, volume_unit=volume_unit, volume_col=vol_col)
                brief = crew_brief(inc, method=detector, volume_unit=volume_unit, volume_col=vol_col)
                st.markdown(f"**In plain words:** {local_inc}")
                st.markdown(f"**Crew brief:** {brief}")
                explain_id = (
                    f"explain_incident_{int(inc['priority'])}_{inc['zone']}_"
                    f"{pd.Timestamp(inc['start']).isoformat()}"
                )
                crew_id = f"crew_note_{explain_id}"
                window_line = (
                    f"Period checked: {test_start:%d %b %Y} to {test_end:%d %b %Y} "
                    f"({test_days} days), {n_zones} areas."
                )
                explain_ctx = f"{facts_inc}\n{window_line}"
                if assistant.has_key():
                    b1, b2 = st.columns(2)
                    if b1.button(
                        "Explain with AI",
                        key=f"btn_{explain_id}",
                        help="Rewrites this warning in plainer words using Grok + project docs.",
                    ):
                        with st.spinner("Rewriting…"):
                            reply = assistant.explain(local_inc, context=explain_ctx, kind="incident")
                        st.session_state[explain_id] = reply
                    if b2.button(
                        "Draft crew note with AI",
                        key=f"btn_{crew_id}",
                        help="Drafts a short job note from this warning "
                        "(read-only; does not confirm a leak).",
                    ):
                        with st.spinner("Drafting crew note…"):
                            reply = assistant.explain(brief, context=facts_inc, kind="crew")
                        st.session_state[crew_id] = reply
                    cached = st.session_state.get(explain_id)
                    if cached is not None:
                        st.markdown("**AI rewrite:**")
                        (st.markdown if cached.ok else st.warning)(cached.text)
                    cached_crew = st.session_state.get(crew_id)
                    if cached_crew is not None:
                        st.markdown("**AI crew note:**")
                        (st.markdown if cached_crew.ok else st.warning)(cached_crew.text)
                else:
                    st.caption(
                        "Optional AI rewrite / crew note needs GROK_API_KEY in .env "
                        "(see Ask AquaWatch). The plain summary and crew brief above always work offline."
                    )
                if has_labels:
                    st.caption(
                        f"Was there a test leak? {inc['simulated_leak']} (answer key, for marking only)."
                    )
        else:
            st.caption(":material/touch_app: Click a row to see the details and what to do next.")

        with st.expander("All columns (for analysts)", icon=":material/table:"):
            analyst = view if has_labels else view.drop(columns=["matches_injected_leak"])
            st.dataframe(
                analyst,
                hide_index=True,
                width="stretch",
                column_config={
                    "start": st.column_config.DatetimeColumn(format="ddd D MMM, HH:mm"),
                    "end": st.column_config.DatetimeColumn(format="ddd D MMM, HH:mm"),
                    f"extra_flow_{flow_unit}": st.column_config.NumberColumn(
                        f"extra flow ({flow_unit})", format="%.1f"
                    ),
                    vol_col: st.column_config.NumberColumn(f"extra water ({volume_unit})", format="%.0f"),
                    "peak_flow_rise": st.column_config.NumberColumn("peak flow rise", format="percent"),
                    f"pressure_change_{pressure_unit}": st.column_config.NumberColumn(
                        f"pressure change ({pressure_unit})", format="%.1f"
                    ),
                    "matches_injected_leak": "matches injected leak?",
                },
            )
        with st.expander("Hour by hour", icon=":material/schedule:"):
            hourly = build_alert_table(scored, prediction_col=pred_col, source=detector)
            hourly = hourly.drop(columns=["rank_score"], errors="ignore")
            st.dataframe(hourly, hide_index=True, width="stretch")

# ---------------------------------------------------------------- chart
with tab_chart:
    st.subheader("Look at one area over time", icon=":material/show_chart:")
    st.markdown(
        "A leak usually shows up as **more water going in than normal** (top chart) and **slightly "
        "lower pressure** (bottom chart). Pick a warning to jump straight to it."
    )
    zones = sorted(scored["zone"].unique())
    busiest = incidents["zone"].value_counts().idxmax() if len(incidents) else zones[0]
    default_zone_idx = zones.index(busiest)

    incident_options = ["None: choose an area and dates"]
    incident_lookup: dict[str, pd.Series] = {}
    if len(incidents):
        for row in incidents.itertuples():
            label = (
                f"#{int(row.priority)} {row.zone} "
                f"{pd.Timestamp(row.start):%d %b %H:%M}–{pd.Timestamp(row.end):%d %b %H:%M}"
            )
            incident_options.append(label)
            incident_lookup[label] = row

    pick = st.selectbox("Jump to a warning", incident_options, key="chart_incident")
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
    zone = left.selectbox("Area", zones, index=default_zone_idx, key="chart_zone")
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
        subplot_titles=(f"Water going in ({flow_unit})", f"Water pressure ({pressure_unit})"),
    )
    fig.add_trace(
        go.Scatter(
            x=z["timestamp"],
            y=z["expected_flow"],
            name="normal amount",
            line={"color": COLORS["usual"], "dash": "dot"},
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=z["timestamp"],
            y=z["flow_index"],
            name="water going in",
            line={"color": COLORS["measured_flow"]},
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
            name="hour with a warning",
            marker={"color": COLORS["flagged"], "size": 7},
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=z["timestamp"],
            y=z["expected_pressure"],
            name="normal pressure",
            line={"color": COLORS["usual"], "dash": "dot"},
            showlegend=False,
        ),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=z["timestamp"],
            y=z["pressure_index"],
            name="pressure",
            line={"color": COLORS["measured_pressure"]},
        ),
        row=2,
        col=1,
    )
    # Detector incidents (light red) for the selected detector in this zone.
    # Only incidents that overlap the chosen dates, or the axis stretches to the whole window.
    win_lo, win_hi = pd.Timestamp(window[0]), pd.Timestamp(window[1])
    zone_incidents = (
        incidents[(incidents["zone"] == zone) & (incidents["end"] >= win_lo) & (incidents["start"] <= win_hi)]
        if len(incidents)
        else incidents
    )
    for ev in zone_incidents.itertuples():
        fig.add_vrect(
            x0=ev.start,
            x1=pd.Timestamp(ev.end) + pd.Timedelta(hours=1),
            fillcolor=COLORS["flagged"],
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
                fillcolor=COLORS["true_leak"],
                opacity=0.18,
                line_width=0,
                row="all",
                col=1,
            )
    fig.update_xaxes(range=[win_lo, win_hi])
    fig.update_layout(
        font=CHART_FONT,
        height=560,
        margin={"l": 10, "r": 10, "t": 40, "b": 10},
        legend={"orientation": "h", "y": -0.08},
    )
    st.plotly_chart(fig, width="stretch", config=PLOT_CONFIG)
    st.caption(
        "Grey dotted line: the normal level for that hour and day. "
        "Red dots and light red bands: warnings. "
        + ("Amber bands: when a test leak was really running (the answer key). " if has_labels else "")
    )

# ---------------------------------------------------------------- metrics
with tab_metrics:
    st.subheader("How well it works", icon=":material/fact_check:")
    if has_labels and comparison is not None:
        st.markdown(
            "AquaWatch was tested on simulated readings with **pretend leaks hidden in them**. Because we "
            "know where the pretend leaks were, we can mark each method: how many leaks it found, and how "
            "often it gave a warning when nothing was wrong."
        )
        with st.container(key="card_metrics_answer"):
            card_header("Is the AI better than a simple check?")
            st.markdown(_plain_ai_answer(comparison))
            scorecard_summary = summarize_comparison(comparison)
            st.markdown(f"**Scorecard in plain words:** {scorecard_summary}")
            scorecard_key = f"explain_scorecard_{choice}_{detector}_{test_start}_{test_end}"
            facts_score = scorecard_facts(
                comparison,
                method=detector,
                dataset=str(choice),
                window=f"{test_start:%d %b %Y} to {test_end:%d %b %Y} ({test_days} days)",
            )
            if assistant.has_key():
                if st.button(
                    "Explain this scorecard with AI",
                    key="btn_explain_scorecard",
                    help="Rewrites the scorecard summary using Grok + project docs.",
                ):
                    with st.spinner("Rewriting…"):
                        reply = assistant.explain(scorecard_summary, context=facts_score, kind="comparison")
                    st.session_state[scorecard_key] = reply
                cached_score = st.session_state.get(scorecard_key)
                if cached_score is not None:
                    (st.markdown if cached_score.ok else st.warning)(cached_score.text)
            else:
                st.caption(
                    "Optional AI rewrite needs GROK_API_KEY in .env (see Ask AquaWatch). "
                    "The plain summary above always works offline."
                )
        with st.expander("The same answer in technical words", icon=":material/notes:"):
            st.markdown(ai_vs_rule_headline(comparison))
            st.markdown(ai_vs_rule_verdict(comparison))
            if "alarm_episodes_per_zone_week" in comparison.columns:
                dens = comparison.set_index("method")["alarm_episodes_per_zone_week"]
                st.caption(
                    "Alarm density (judged episodes per zone-week) sits beside false alarms per "
                    "zone-week in the table below. A method that catches many leaks mainly because "
                    "it alarms often is not more precise — compare density with the Flow + pressure "
                    "rule and with random alarms at the same budget."
                    + (
                        f" On this window: AI {dens.get('Isolation Forest', float('nan')):.1f}, "
                        f"rule {dens.get('Flow + pressure rule', float('nan')):.1f}."
                        if dens.get("Isolation Forest") == dens.get("Isolation Forest")
                        and dens.get("Flow + pressure rule") == dens.get("Flow + pressure rule")
                        else ""
                    )
                )

        st.space("small")
        st.markdown(
            "**Every method side by side.** A good method has a **long bar on the left** (found more "
            "test leaks) and a **short bar on the right** (fewer false warnings)."
        )
        board = comparison.assign(
            caught_share=comparison["events_detected"] / comparison["events_total"],
            kind=comparison["method"].map(
                lambda m: "Random (the floor)" if m == RANDOM_NAME else DETECTOR_KIND.get(m, "Rule")
            ),
            label=comparison["method"].map(lambda m: "Random guesses" if m == RANDOM_NAME else m),
        ).iloc[::-1]  # plotly draws the first row at the bottom
        kind_color = {
            "Rule": "#64748B",  # slate, so the white bar labels stay readable
            "AI": COLORS["measured_flow"],
            "AI + rules": "#34D399",
            "Random (the floor)": COLORS["flagged"],
        }
        colors = board["kind"].map(kind_color)
        sides = make_subplots(
            rows=1,
            cols=2,
            shared_yaxes=True,
            horizontal_spacing=0.1,
            subplot_titles=("Test leaks found", "False warnings a week (per area)"),
        )
        sides.add_trace(
            go.Bar(
                y=board["label"],
                x=board["caught_share"],
                orientation="h",
                marker_color=colors,
                text=[
                    f"{int(c)}/{int(t)}"
                    for c, t in zip(board["events_detected"], board["events_total"], strict=True)
                ],
                textposition="auto",
                hovertemplate="%{y}: found %{x:.0%} of the test leaks<extra></extra>",
                showlegend=False,
            ),
            row=1,
            col=1,
        )
        sides.add_trace(
            go.Bar(
                y=board["label"],
                x=board["false_alarms_per_zone_week"],
                orientation="h",
                marker_color=colors,
                text=[f"{v:.1f}" for v in board["false_alarms_per_zone_week"]],
                textposition="outside",
                cliponaxis=False,
                hovertemplate="%{y}: %{x:.1f} false warnings per area per week<extra></extra>",
                showlegend=False,
            ),
            row=1,
            col=2,
        )
        sides.update_xaxes(tickformat=".0%", range=[0, 1], tickvals=[0, 0.5, 1], row=1, col=1)
        sides.update_yaxes(tickfont={"size": 14})
        sides.update_layout(
            font=CHART_FONT, height=60 + 46 * len(board), margin={"l": 10, "r": 10, "t": 40, "b": 10}
        )
        st.plotly_chart(sides, width="stretch", config=PLOT_CONFIG)
        st.caption(
            ":blue-badge[AI] :green-badge[AI and simple checks voting together] :gray-badge[Simple checks] "
            ":red-badge[Random guesses] Random guesses show what pure luck would get: a useful method "
            "must beat them."
        )

        with st.expander("What each method does", icon=":material/list:"):
            st.markdown(
                "\n".join(
                    f"- **{name}** ({DETECTOR_KIND.get(name, 'simple check')}): {DETECTOR_HELP[name]}"
                    for name in METHODS
                    if name in DETECTOR_HELP
                )
                + "\n- **Random guesses**: warnings at random times, as many as the AI raises. "
                "Any useful method must do better."
            )
        with st.expander("The full scorecard (for analysts)", icon=":material/table:"):
            st.caption(
                "Scored per leak, not per hour. Ranges are 95% confidence intervals: with about 20 leaks, "
                "small differences can be chance. The random row raises as many alarms as the AI, at "
                "random times: any useful method must beat it. Point-wise rates are shown last and must "
                "not be quoted on their own."
            )
            st.dataframe(format_comparison(comparison), hide_index=True, width="stretch")
            events_path = settings.get("events")
            if events_path is not None and Path(events_path).exists():
                st.markdown("**Leaks caught, by size** (leak flow as % of the zone's average inflow)")
                events_table = pd.read_csv(events_path)
                st.dataframe(
                    detection_by_leak_size(scored, METHODS, events_table), hide_index=True, width="stretch"
                )
            elif settings.get("dataset_key") == "demo":
                st.caption(
                    "This demo CSV has hourly leak labels but no separate events file; "
                    "event counts above come from the labels."
                )
    else:
        st.info(
            "This data has no test leaks, so the methods cannot be marked. The warnings still work.",
            icon=":material/help:",
        )
    with st.expander("How the AI works", icon=":material/psychology:"):
        st.markdown(HOW_AI_WORKS)
    st.warning(
        "This is a test on simulated data only. It has not been tried on real NWC meter readings.",
        icon=":material/science:",
    )

# ---------------------------------------------------------------- insights
with tab_insights:
    st.subheader("How big should each area be?", icon=":material/grid_view:")
    st.markdown(
        "A leak is easier to spot in a **small area**, because the leaking water is a bigger share of "
        "everything going in. This study simulated areas of different sizes, each with small, medium "
        "and large leaks, to see which ones AquaWatch finds within a day. (It does not change with the "
        "readings chosen in the sidebar.)"
    )
    with st.expander("How the study was done", icon=":material/science:"):
        st.caption(
            "From scripts/dma_sizing_study.py: areas (DMAs) of 10-200 m³/h simulated side by side, each with "
            "leaks of 2, 5 and 10 m³/h, over 4 seeds, with the last 60 days held out. Demand noise follows "
            "customer count (assumed 600 L per customer per day). 1 m³/h = 1,000 litres an hour."
        )
    sizing_csv = config.SIM_DIR / "sizing" / "dma_sizing_results.csv"
    share_csv = config.SIM_DIR / "sizing" / "dma_sizing_by_leak_share.csv"
    if not sizing_csv.exists():
        st.info("Run scripts/dma_sizing_study.py (simulate, then analyse) to create these results.")
    else:
        sizing = pd.read_csv(sizing_csv)
        st.markdown(
            "**Rule of thumb:** AquaWatch almost always finds a leak within a day once the leak is about "
            "**one fifth (20%) or more** of the water going into the area, and usually misses it below "
            "**one tenth (10%)**. So smaller areas catch smaller leaks. For example, to catch a leak of "
            "5,000 litres an hour quickly, an area should take in no more than about 25,000 litres an "
            "hour, roughly 1,000 customers."
        )
        pick = st.selectbox(
            "Method", list(METHODS), index=list(METHODS).index(detector), key="insights_detector"
        )
        part = sizing[sizing["method"] == pick].assign(rate=lambda d: d["caught_24h"] / d["leaks"])
        grid = part.pivot(index="zone_m3h", columns="leak_m3h", values="rate").sort_index()
        counts = part.pivot(index="zone_m3h", columns="leak_m3h", values="leaks").sort_index()
        caught = part.pivot(index="zone_m3h", columns="leak_m3h", values="caught_24h").sort_index()
        text = caught.astype(int).astype(str) + "/" + counts.astype(int).astype(str)
        heat = go.Figure(
            go.Heatmap(
                z=grid.to_numpy(),
                x=[f"leak of {c * 1000:,.0f} L/h" for c in grid.columns],
                y=[f"area taking {r * 1000:,.0f} L/h" for r in grid.index],
                text=text.to_numpy(),
                texttemplate="%{text}",
                colorscale="Blues",
                zmin=0,
                zmax=1,
                colorbar={"title": "found<br>within<br>a day"},
            )
        )
        heat.update_layout(height=380, margin={"l": 10, "r": 10, "t": 10, "b": 10})
        st.plotly_chart(heat, width="stretch", config=PLOT_CONFIG)
        fa = part.groupby("zone_m3h")["false_alarms_per_week"].first()
        st.caption(
            "Each box: leaks found within a day, out of leaks tested. Darker blue means more were found. "
            f"False warnings per area per week for {pick}: "
            + ", ".join(f"{z * 1000:,.0f} L/h: {v:.2f}" for z, v in fa.items())
            + "."
        )
        if share_csv.exists():
            with st.expander(
                "Every method, by leak size as a share of the area's water", icon=":material/table:"
            ):
                st.dataframe(pd.read_csv(share_csv), hide_index=True, width="stretch")
        st.warning(
            "Simulated network, not matched to NWC's real network, and only 4-12 leaks per box. Use it "
            "to plan area sizes for a pilot, then confirm on real readings."
        )

    with st.expander("Industry planning language: NRW, UARL and ILI", icon=":material/analytics:"):
        from aquawatch.nrw import demo_scenario

        nrw = demo_scenario()
        st.markdown(
            "Utilities often talk about **non-revenue water (NRW)** and the "
            "**Infrastructure Leakage Index (ILI)** (Lambert / IWA). These numbers are a "
            "**documented demo scenario** for planning talk — not a measurement of real NWC losses "
            "or of water AquaWatch has “saved”."
        )
        c1, c2, c3 = st.columns(3)
        c1.metric("NRW (demo)", f"{nrw.nrw_share:.0%}", help=f"{nrw.nrw_m3:,.0f} m³/year")
        c2.metric("ILI (demo)", f"{nrw.ili:.1f}")
        c3.metric("Band", nrw.world_bank_band.split(":")[0])
        st.caption(nrw.note)
        st.caption("CLI: `aquawatch nrw` (or pass your own annual volumes).")

# ---------------------------------------------------------------- ask aquawatch (chat)
CHAT_SUGGESTIONS = (
    "What is AquaWatch, in simple words?",
    "Which area should a crew visit first, and why?",
    "How does the AI decide something is unusual?",
    "What can AquaWatch not do yet?",
    "What are all its features, and how much does it use AI?",
)


def _chat_turn(user_text: str, run) -> None:
    """Show the user's message, run the assistant or action, show and remember the reply."""
    history = st.session_state.setdefault("chat_history", [])
    with chat_log.chat_message("user"):
        st.markdown(user_text)
    with chat_log.chat_message("assistant", avatar=":material/water_drop:"):
        with st.spinner("Thinking…" if run is None else "Running…"):
            reply = (
                assistant.ask(user_text, history, _chat_context())
                if run is None
                else assistant.run_action(run)
            )
        (st.markdown if reply.ok else st.warning)(reply.text)
    history += [("user", user_text), ("assistant", reply.text)]


with tab_chat:
    st.subheader("Ask AquaWatch", icon=":material/forum:")
    st.caption(
        "Ask anything about AquaWatch, the warnings on screen, or how it works. Answers come from "
        "**Grok** with local retrieval over project docs (RAG). It uses only those docs plus what is "
        "on screen — it cannot change files. AI answers can be wrong, so check anything important. "
        "Needs ``GROK_API_KEY`` in ``.env``."
    )
    problem = assistant.setup_problem()
    if problem:
        st.info(problem, icon=":material/info:")

    with st.container(key="card_actions"):
        card_header("Quick actions", "Safe checks AquaWatch runs itself. None of them change any files.")
        action_cols = st.columns(3)
        clicked_action = None
        for i, (key, action) in enumerate(assistant.SAFE_ACTIONS.items()):
            label = action.label + (" (slow)" if action.slow else "")
            if action_cols[i % 3].button(
                label, key=f"action_{key}", help=action.description, width="stretch"
            ):
                clicked_action = key

    st.markdown("**Try asking**")
    suggestion = st.pills("Try asking", CHAT_SUGGESTIONS, key="chat_suggestion", label_visibility="collapsed")
    chat_log = st.container()
    for role, text in st.session_state.get("chat_history", []):
        avatar = ":material/water_drop:" if role == "assistant" else None
        with chat_log.chat_message(role, avatar=avatar):
            st.markdown(text)
    question = st.chat_input("Ask about AquaWatch…", key="chat_input", disabled=problem is not None)

    if clicked_action:
        _chat_turn(f"Run: {assistant.SAFE_ACTIONS[clicked_action].label}", clicked_action)
    elif question and problem is None:
        _chat_turn(question, None)
    elif suggestion and problem is None and st.session_state.get("_last_suggestion") != suggestion:
        st.session_state["_last_suggestion"] = suggestion
        _chat_turn(suggestion, None)

    if st.session_state.get("chat_history") and st.button("Clear the chat", icon=":material/delete_sweep:"):
        st.session_state["chat_history"] = []
        st.session_state.pop("_last_suggestion", None)
        st.rerun()

# ---------------------------------------------------------------- live warnings (D3)
# Reads the operational store through the AquaWatch API (`aquawatch serve`), and lets
# a crew lead move a warning through the workflow. The other tabs are the research
# view and never need the API. Nothing here touches an operational system.
LIVE_STATUS = {
    "new": "New",
    "acknowledged": "Acknowledged",
    "field_check": "Crew checking",
    "closed": "Closed",
}
LIVE_OUTCOMES = {
    "no_leak_found": "No leak found",
    "leak_confirmed": "Leak found by the crew",
    "data_issue": "Meter or data problem",
    "planned_work": "Planned work (e.g. mains flushing)",
    "theft_suspected": "Suspected illegal connection",
}
LIVE_FILTERS = ["Open", "All", *LIVE_STATUS.values()]


@st.cache_data(ttl=10, show_spinner=False)
def _live_snapshot(url: str, status: str | None) -> tuple[dict, list[dict]]:
    """Health and incidents from the API; cached briefly so other tabs stay fast."""
    client = ApiClient(url)
    return client.health(), client.incidents(status)


def _live_health_strip(health: dict) -> None:
    state = health.get("status")
    stale = health.get("stale_zones") or []
    if state == "empty":
        st.info(
            "The live store is empty. Load readings and score them first: "
            '`aquawatch replay --dataset simulated --until "2026-07-31 00:00"` then `aquawatch score`.',
            icon=":material/inventory_2:",
        )
        return
    c1, c2, c3 = st.columns(3)
    with c1.container(border=True):
        if state == "ok":
            st.markdown(":green[:material/check_circle:] **Data is up to date**")
        else:
            st.markdown(f":orange[:material/schedule:] **{len(stale)} area(s) behind**")
        st.caption(
            f"Every area has readings within {health.get('stale_after_hours')} hours of the newest."
            if not stale
            else "Behind: " + ", ".join(stale)
        )
    with c2.container(border=True):
        st.markdown(f"**{health.get('open_incidents', 0)} open warning(s)**")
        st.caption("Not yet closed by a crew.")
    with c3.container(border=True):
        latest = str(health.get("latest_reading") or "–").replace("T", " ")[:16]
        st.markdown(f"**Newest reading: {latest}**")
        st.caption("Simulated hourly data, replayed into the store.")


def _live_detail(client: ApiClient, incident_id: str) -> None:
    try:
        item = client.incident(incident_id)
    except (ApiError, ApiUnavailable) as exc:
        st.warning(f"Could not load this warning: {exc}", icon=":material/error:")
        return
    status = item["status"]
    st.markdown(
        f"**{item['zone']}** · {LIVE_STATUS.get(status, status)} · "
        f"{str(item['start']).replace('T', ' ')[:16]} for {item['hours']} h"
    )
    st.markdown(item["reason"])
    st.caption(item["meaning"])
    if item.get("outcome"):
        st.markdown(f"Outcome: **{LIVE_OUTCOMES.get(item['outcome'], item['outcome'])}**")

    events = pd.DataFrame(item.get("events") or [])
    if not events.empty:
        trail = pd.DataFrame(
            {
                "When (UTC)": events["at"].astype(str).str.replace("T", " ").str[:19],
                "Who": events["actor"],
                "Change": events["from_status"].map(lambda s: LIVE_STATUS.get(s, "–") if s else "–")
                + " → "
                + events["to_status"].map(lambda s: LIVE_STATUS.get(s, s)),
                "Note": events["note"].fillna(""),
            }
        )
        st.markdown("**History (audit trail)**")
        st.dataframe(trail, hide_index=True, width="stretch")

    step = NEXT_STEP.get(status)
    if step is None:
        st.success("Closed. No further steps.", icon=":material/task_alt:")
        return
    to_status, label = step
    with st.form(f"live_step_{incident_id}", border=True):
        st.markdown(f"**Next step: {label.lower()}**")
        st.text_input("Your name or crew", value="crew", max_chars=80, key=f"live_actor_{incident_id}")
        if to_status.value == "closed":
            st.selectbox(
                "What did the crew find?",
                list(LIVE_OUTCOMES),
                format_func=lambda o: LIVE_OUTCOMES[o],
                key=f"live_outcome_{incident_id}",
            )
        st.text_area("Note (optional)", max_chars=1000, height=80, key=f"live_note_{incident_id}")
        st.form_submit_button(
            label,
            type="primary",
            icon=":material/arrow_forward:",
            on_click=_live_submit,
            args=(client.url, incident_id, to_status.value),
        )


def _live_submit(url: str, incident_id: str, to_status: str) -> None:
    """Form callback: runs before the redraw, so the table already shows the new status."""
    state = st.session_state
    try:
        ApiClient(url).transition(
            incident_id,
            to_status,
            outcome=state.get(f"live_outcome_{incident_id}") if to_status == "closed" else None,
            actor=str(state.get(f"live_actor_{incident_id}") or "crew"),
            note=str(state.get(f"live_note_{incident_id}") or ""),
        )
    except ApiError as exc:
        state["live_flash"] = ("warning", f"Not saved: {exc.detail}")
    except ApiUnavailable as exc:
        state["live_flash"] = ("warning", f"Not saved: {exc}")
    else:
        state["live_flash"] = ("success", f"Saved: {LIVE_STATUS.get(to_status, to_status)}")
    _live_snapshot.clear()


def _live_overview_charts(rows: list[dict]) -> None:
    """Where the crews' work stands, and which areas have open warnings."""
    frame = pd.DataFrame(rows)
    order = list(LIVE_STATUS)
    per_status = frame["status"].value_counts().reindex(order, fill_value=0)
    open_rows = frame[frame["status"] != "closed"]
    per_zone = open_rows["zone"].value_counts().sort_values()
    left, right = st.columns(2, gap="medium")
    with left, st.container(key="card_live_status", height="stretch"):
        card_header("Where the work stands", "Every warning, by its step in the workflow.")
        labels = [LIVE_STATUS[s] for s in order][::-1]
        fig = go.Figure(
            go.Bar(
                x=per_status.to_numpy()[::-1],
                y=labels,
                orientation="h",
                marker={"color": COLORS["measured_flow"], "line": {"width": 0}, "cornerradius": 4},
                text=per_status.to_numpy()[::-1],
                textposition="outside",
                textfont={"color": "#E6EDF7"},
                cliponaxis=False,
                hovertemplate="%{y}: %{x}<extra></extra>",
            )
        )
        style_fig(fig, 220)
        fig.update_layout(margin={"l": 6, "r": 40, "t": 10, "b": 6})
        fig.update_xaxes(visible=False)
        st.plotly_chart(fig, width="stretch", config=PLOT_CONFIG)
    with right, st.container(key="card_live_zones", height="stretch"):
        card_header("Open warnings by area", "Not yet closed by a crew.")
        if per_zone.empty:
            st.success("No open warnings.", icon=":material/check_circle:")
        else:
            fig = go.Figure(
                go.Bar(
                    x=per_zone.to_numpy(),
                    y=per_zone.index,
                    orientation="h",
                    marker={"color": COLORS["measured_pressure"], "line": {"width": 0}, "cornerradius": 4},
                    text=per_zone.to_numpy(),
                    textposition="outside",
                    textfont={"color": "#E6EDF7"},
                    cliponaxis=False,
                    hovertemplate="%{y}: %{x} open<extra></extra>",
                )
            )
            style_fig(fig, 90 + 40 * len(per_zone))
            fig.update_layout(margin={"l": 6, "r": 40, "t": 10, "b": 6})
            fig.update_xaxes(visible=False)
            st.plotly_chart(fig, width="stretch", config=PLOT_CONFIG)


@st.fragment
def _live_warnings() -> None:
    url = base_url()
    head, refresh = st.columns([3, 1], vertical_alignment="bottom")
    head.caption(
        f"Straight from the AquaWatch API at `{url}`: the warnings the hourly scoring job stored, "
        "and what crews have done about them. A warning means *go and check*, not *a leak is confirmed*."
    )
    if refresh.button("Refresh", icon=":material/refresh:", key="live_refresh", width="stretch"):
        _live_snapshot.clear()

    flash = st.session_state.pop("live_flash", None)
    if flash and flash[0] == "success":
        st.success(flash[1], icon=":material/check:")
    elif flash:
        st.warning(flash[1], icon=":material/block:")

    shown = st.segmented_control("Show", LIVE_FILTERS, default="Open", key="live_filter") or "Open"
    by_label = {v: k for k, v in LIVE_STATUS.items()}
    try:
        health, rows = _live_snapshot(url, by_label.get(shown))
    except ApiUnavailable:
        st.info(
            "The live view needs the AquaWatch API, and it is not answering. Start it in another "
            "window with `aquawatch serve` (or `docker compose up`), then press **Refresh**. "
            "Every other tab works without it.",
            icon=":material/cloud_off:",
        )
        return
    except ApiError as exc:
        st.warning(f"The API answered with an error: {exc.detail}", icon=":material/error:")
        return

    _live_health_strip(health)
    try:
        # "Open" and "All" already fetched every warning; other filters fetch them once more (cached).
        everything = rows if by_label.get(shown) is None else _live_snapshot(url, None)[1]
    except (ApiError, ApiUnavailable):
        everything = []
    if everything:
        _live_overview_charts(everything)
    if shown == "Open":
        rows = [r for r in rows if r.get("status") != "closed"]
    if not rows:
        st.success(f"No warnings to show ({shown.lower()}).", icon=":material/check_circle:")
        return

    table = pd.DataFrame(rows)
    view = pd.DataFrame(
        {
            "Area": table["zone"],
            "Started": table["start_ts"].astype(str).str.replace("T", " ").str[:16],
            "Hours": table["hours"],
            "Extra water (est.)": table["est_volume"].round(0),
            "Status": table["status"].map(lambda s: LIVE_STATUS.get(s, s)),
            "Why": table["reason"],
        }
    )
    st.dataframe(
        view,
        hide_index=True,
        width="stretch",
        column_config={
            "Extra water (est.)": st.column_config.NumberColumn(
                help="Same units as the meter data (m³ for the simulated network).", format="%.0f"
            ),
            "Why": st.column_config.TextColumn(width="large"),
        },
    )
    options = table["incident_id"].tolist()
    names = {
        r["incident_id"]: f"{r['zone']} · {str(r['start_ts']).replace('T', ' ')[:16]} · "
        f"{LIVE_STATUS.get(r['status'], r['status'])}"
        for r in rows
    }
    chosen = st.selectbox("Open a warning", options, format_func=names.get, key="live_pick")
    if chosen:
        with st.container(border=True):
            _live_detail(ApiClient(url), chosen)


with tab_live:
    st.subheader("Live warnings", icon=":material/sensors:")
    _live_warnings()


# Expose for AppTest timing helpers (not shown in UI).
st.session_state["_aquawatch_score_source"] = score_source
st.session_state["_aquawatch_load_note"] = prepared_at or score_source

# ---------------------------------------------------------------- warm-up
# Saved scores skip fitting, but "Try it" needs the fitted detectors. Fit them here,
# after every tab has been drawn, so the page is usable at once and the first
# "Add the leak and check" click on stage does not have to train. st.cache_resource
# keeps them for the life of the server.
if choice != UPLOAD and score_source == "saved":
    _score_live(str(path), file_sha256(path), cutoff, cfg.fingerprint())  # fits, then scores once
