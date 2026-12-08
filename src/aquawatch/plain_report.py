"""Local plain-language report summaries (no LLM). Optional Grok rewrite via explain_prompt.

Always-on helpers for the app and ``aquawatch evaluate``. An alert still means
investigate, not leak confirmed. Numbers come only from the tables/rows you pass in.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pandas as pd

from aquawatch.metrics import RANDOM_NAME, ai_vs_rule_verdict

DISCLAIMER = (
    "These results use simulated data. A warning means investigate this pattern, "
    "not that a leak is confirmed."
)

# Methods we always try to quote on a scorecard fact sheet (if present).
_SCORECARD_FOCUS = (
    "Isolation Forest",
    "Flow + pressure rule",
    RANDOM_NAME,
    "Vote (k of 4)",
)


def summarize_comparison(table: pd.DataFrame, *, disclaimer: str | None = None) -> str:
    """3–6 short sentences on the held-out scorecard, ending with the honesty disclaimer."""
    tip = disclaimer or DISCLAIMER
    if table is None or table.empty or "method" not in table.columns:
        return f"No comparison table to summarise. {tip}"
    body = ai_vs_rule_verdict(table).strip()
    if not body.endswith("."):
        body += "."
    return f"{body} {tip}"


def _volume_key(row: Mapping[str, Any] | pd.Series, volume_col: str | None) -> str | None:
    if volume_col is not None:
        return volume_col
    for key in row.keys():
        if str(key).startswith("est_volume") or str(key) in ("volume", "est_volume"):
            return str(key)
    return None


def _warning_head(row: Mapping[str, Any] | pd.Series) -> str:
    priority = row.get("priority")
    if (
        priority is not None
        and str(priority) != ""
        and not (isinstance(priority, float) and pd.isna(priority))
    ):
        try:
            return f"Warning #{int(priority)}"
        except (TypeError, ValueError):
            return f"Warning {priority}"
    return "Warning"


def summarize_incident(
    row: Mapping[str, Any] | pd.Series,
    *,
    volume_unit: str = "m³",
    volume_col: str | None = None,
) -> str:
    """Crew-facing paragraph for one warning / incident row (no LLM)."""
    zone = str(row.get("zone", "this area"))
    hours = int(row.get("hours", 0) or 0)
    reason = str(row.get("reason") or "").strip()
    next_step = str(row.get("next_step") or "").strip()
    start = row.get("start")

    vol_key = _volume_key(row, volume_col)
    volume = float(row.get(vol_key, 0) or 0) if vol_key else 0.0

    head = _warning_head(row)
    when = ""
    if start is not None and not (isinstance(start, float) and pd.isna(start)):
        when = f" starting {pd.Timestamp(start):%d %b %Y %H:%M}"
    span = f"{hours} hour{'s' if hours != 1 else ''}"
    parts = [
        f"{head} in {zone}{when} lasted about {span}.",
        f"Estimated extra water: about {volume:,.0f} {volume_unit}.",
    ]
    if reason:
        parts.append(reason if reason.endswith(".") else reason + ".")
    if next_step:
        parts.append(next_step if next_step.endswith(".") else next_step + ".")
    parts.append(DISCLAIMER)
    return " ".join(parts)


def incident_facts(
    row: Mapping[str, Any] | pd.Series,
    *,
    method: str = "",
    volume_unit: str = "m³",
    volume_col: str | None = None,
) -> str:
    """Structured lines for one warning (for Explain / crew prompts). No leak labels."""
    zone = str(row.get("zone", "this area"))
    hours = int(row.get("hours", 0) or 0)
    reason = str(row.get("reason") or "").strip()
    next_step = str(row.get("next_step") or "").strip()
    status = str(row.get("status") or "").strip()
    start = row.get("start")
    vol_key = _volume_key(row, volume_col)
    volume = float(row.get(vol_key, 0) or 0) if vol_key else 0.0

    lines = [
        f"Id: {_warning_head(row)}",
        f"Area: {zone}",
    ]
    if start is not None and not (isinstance(start, float) and pd.isna(start)):
        lines.append(f"Started: {pd.Timestamp(start):%d %b %Y %H:%M}")
    lines.append(f"Duration: {hours} hour{'s' if hours != 1 else ''}")
    lines.append(f"Estimated extra water: {volume:,.0f} {volume_unit}")
    if method:
        lines.append(f"Method raising this warning: {method}")
    if status:
        lines.append(f"Status: {status}")
    if reason:
        lines.append(f"What AquaWatch saw: {reason}")
    if next_step:
        lines.append(f"Suggested next step: {next_step}")
    return "\n".join(lines)


def crew_brief(
    row: Mapping[str, Any] | pd.Series,
    *,
    method: str = "",
    volume_unit: str = "m³",
    volume_col: str | None = None,
) -> str:
    """Always-on offline crew checklist from the warning row only (no LLM, no labels)."""
    zone = str(row.get("zone", "this area"))
    hours = int(row.get("hours", 0) or 0)
    reason = str(row.get("reason") or "").strip()
    next_step = str(row.get("next_step") or "").strip()
    status = str(row.get("status") or "").strip()
    start = row.get("start")
    vol_key = _volume_key(row, volume_col)
    volume = float(row.get(vol_key, 0) or 0) if vol_key else 0.0

    when = ""
    if start is not None and not (isinstance(start, float) and pd.isna(start)):
        when = f" from {pd.Timestamp(start):%d %b %Y %H:%M}"

    lines = [
        f"Crew brief — {_warning_head(row)} in {zone}{when} ({hours} h).",
        f"Estimated extra water during the warning: about {volume:,.0f} {volume_unit}.",
    ]
    if method:
        lines.append(f"Flagged by: {method}.")
    if reason:
        lines.append(f"Pattern: {reason if reason.endswith('.') else reason + '.'}")
    lines.append("Checklist:")
    lines.append("1. Check that the area's meter is working (flat-line, stuck, or zero readings).")
    lines.append("2. If the meter looks fine, send a crew for an acoustic survey on site.")
    if next_step:
        step = next_step if next_step.endswith(".") else next_step + "."
        lines.append(f"3. Follow the recorded next step: {step}")
    else:
        lines.append("3. Record what the crew finds and close or escalate the warning.")
    if status:
        lines.append(f"Current status on screen: {status}.")
    lines.append(DISCLAIMER)
    return " ".join(lines)


def scorecard_facts(
    table: pd.DataFrame,
    *,
    method: str = "",
    dataset: str = "",
    window: str = "",
) -> str:
    """Compact scorecard lines for Explain / evaluate --explain (numbers from the table only)."""
    if table is None or table.empty or "method" not in table.columns:
        return "No scorecard table available."

    by = table.set_index("method")
    header: list[str] = []
    if dataset:
        header.append(f"Dataset: {dataset}")
    if window:
        header.append(f"Window: {window}")
    if method:
        header.append(f"Method shown in the app: {method}")

    lines = list(header)
    lines.append("Scorecard (held-out):")

    ordered: list[str] = []
    for name in _SCORECARD_FOCUS:
        if name in by.index and name not in ordered:
            ordered.append(name)
    for name in by.index:
        if name not in ordered:
            ordered.append(str(name))

    for name in ordered:
        row = by.loc[name]
        if isinstance(row, pd.DataFrame):
            row = row.iloc[0]
        caught = int(row["events_detected"]) if "events_detected" in row.index else 0
        total = int(row["events_total"]) if "events_total" in row.index else 0
        fa = row["false_alarms_per_zone_week"] if "false_alarms_per_zone_week" in row.index else float("nan")
        fa_s = "n/a" if pd.isna(fa) else f"{float(fa):.1f}"
        med = row["median_hours_to_detect"] if "median_hours_to_detect" in row.index else float("nan")
        med_s = "" if pd.isna(med) else f"; median {float(med):.0f} h to first alarm"
        lines.append(f"- {name}: {caught} of {total} test leaks; {fa_s} false/zone-week{med_s}")

    return "\n".join(lines)


def priority_brief(
    by_zone: pd.DataFrame,
    *,
    all_zones: list[str] | tuple[str, ...] | None = None,
    volume_unit: str = "m³",
    volume_col: str = "volume",
    count_col: str = "incidents",
) -> str:
    """Always-on 'who goes first' paragraph from zone aggregates (no LLM, no labels)."""
    if by_zone is None or by_zone.empty:
        zones = list(all_zones or [])
        if not zones:
            return f"No areas to prioritise. {DISCLAIMER}"
        return (
            f"No warnings in {len(zones)} area{'s' if len(zones) != 1 else ''} "
            f"in this window — nothing to send a crew for yet. {DISCLAIMER}"
        )
    ordered = by_zone.sort_values(volume_col, ascending=False).reset_index(drop=True)
    lines: list[str] = ["Where to investigate first (by estimated extra water in warnings):"]
    for i, row in ordered.iterrows():
        zone = str(row["zone"])
        vol = float(row[volume_col])
        n = int(row[count_col])
        label = "Go first" if i == 0 else "Check soon"
        lines.append(
            f"{i + 1}. {label} — {zone}: about {vol:,.0f} {volume_unit} extra, "
            f"{n} warning{'s' if n != 1 else ''}."
        )
    if all_zones:
        quiet = [z for z in all_zones if z not in set(ordered["zone"].astype(str))]
        if quiet:
            lines.append("Looks normal (no warnings in this window): " + ", ".join(sorted(quiet)) + ".")
    lines.append(
        "This ranking is from AquaWatch warnings only — investigate, do not treat as confirmed leaks."
    )
    lines.append(DISCLAIMER)
    return " ".join(lines)


def _pressure_change_key(row: Mapping[str, Any] | pd.Series) -> str | None:
    if "pressure_change" in row.keys():
        return "pressure_change"
    for key in row.keys():
        if str(key).startswith("pressure_change"):
            return str(key)
    return None


def _episode_stats_from_scored(
    scored: pd.DataFrame,
    *,
    zone: str,
    start: Any,
    end: Any,
) -> tuple[float | None, float | None]:
    """Peak flow_rel_dev and mean pressure_dev for one zone/time window (label-free)."""
    if scored is None or scored.empty:
        return None, None
    need = {"zone", "timestamp", "flow_rel_dev", "pressure_dev"}
    if not need.issubset(scored.columns):
        return None, None
    try:
        t0 = pd.Timestamp(start)
        t1 = pd.Timestamp(end)
    except (TypeError, ValueError):
        return None, None
    mask = (
        (scored["zone"].astype(str) == str(zone)) & (scored["timestamp"] >= t0) & (scored["timestamp"] <= t1)
    )
    window = scored.loc[mask]
    if window.empty:
        return None, None
    peak = float(window["flow_rel_dev"].max())
    press = float(window["pressure_dev"].mean())
    return peak, press


def _enrich_why_lines(
    row: Mapping[str, Any] | pd.Series,
    *,
    scored: pd.DataFrame | None = None,
    pressure_unit: str = "m",
) -> list[str]:
    """Peak flow rise and mean pressure change from the row or scored window."""
    extras: list[str] = []
    peak: float | None = None
    press: float | None = None
    if "peak_flow_rise" in row.keys():
        raw = row.get("peak_flow_rise")
        if raw is not None and not (isinstance(raw, float) and pd.isna(raw)):
            peak = float(raw)
    press_key = _pressure_change_key(row)
    if press_key is not None:
        raw = row.get(press_key)
        if raw is not None and not (isinstance(raw, float) and pd.isna(raw)):
            press = float(raw)
    if (peak is None or press is None) and scored is not None:
        start, end = row.get("start"), row.get("end")
        if start is not None and end is not None:
            s_peak, s_press = _episode_stats_from_scored(
                scored, zone=str(row.get("zone", "")), start=start, end=end
            )
            if peak is None:
                peak = s_peak
            if press is None:
                press = s_press
    if peak is not None:
        extras.append(f"Peak flow above normal during the warning: {peak:.0%}.")
    if press is not None:
        extras.append(f"Mean pressure change during the warning: {press:+.1f} {pressure_unit}.")
    return extras


def investigation_brief(
    incidents: pd.DataFrame | None,
    by_zone: pd.DataFrame | None,
    *,
    method: str = "",
    scored: pd.DataFrame | None = None,
    top_n: int = 5,
    volume_unit: str = "m³",
    volume_col: str | None = None,
    all_zones: list[str] | tuple[str, ...] | None = None,
    pressure_unit: str = "m",
) -> str:
    """Offline pack: visit order + why the top warnings were reported (no LLM).

    Numbers come only from the incident / zone tables (and optional scored
    episode stats). Grok may rewrite this pack; it must not invent alarms.
    """
    zone_vol_col = "volume"
    if by_zone is not None and not by_zone.empty and "volume" not in by_zone.columns:
        zone_vol_col = volume_col or "volume"
    visit = priority_brief(
        by_zone if by_zone is not None else pd.DataFrame(),
        all_zones=all_zones,
        volume_unit=volume_unit,
        volume_col=zone_vol_col,
        count_col="incidents",
    )
    # Drop the trailing disclaimer from the visit block; we append one at the end.
    if visit.endswith(DISCLAIMER):
        visit = visit[: -len(DISCLAIMER)].rstrip()

    sections: list[str] = [f"Investigation brief. {visit}"]

    if incidents is None or incidents.empty:
        sections.append("No warnings to explain in this window.")
        sections.append(DISCLAIMER)
        return " ".join(sections)

    vol_key = volume_col or _volume_key(incidents.iloc[0], None) or "volume"
    ordered = incidents.copy()
    if "priority" in ordered.columns:
        ordered = ordered.sort_values("priority", ascending=True)
    elif vol_key in ordered.columns:
        ordered = ordered.sort_values(vol_key, ascending=False)
    top = ordered.head(max(1, int(top_n)))

    why_blocks: list[str] = ["Why the top warnings were reported:"]
    for _, row in top.iterrows():
        facts = incident_facts(
            row,
            method=method,
            volume_unit=volume_unit,
            volume_col=vol_key if vol_key in row.index else None,
        )
        extras = _enrich_why_lines(row, scored=scored, pressure_unit=pressure_unit)
        block = facts
        if extras:
            block = facts + "\n" + "\n".join(extras)
        why_blocks.append(block)
    sections.append("\n\n".join(why_blocks))
    sections.append(DISCLAIMER)
    return "\n\n".join(sections)


def explain_prompt(kind: str, local_summary: str, context: str = "") -> str:
    """Fixed ask prompt: rewrite the local summary; do not invent numbers."""
    if kind == "crew":
        parts = [
            "Draft a short AquaWatch job note for a field crew from the local crew brief "
            "and incident facts below.",
            "Rules: use only the facts and numbers given.",
            "Do not invent metrics, water savings, NWC endorsement, or field findings.",
            "Do not diagnose a leak or say a leak is confirmed — a warning means investigate.",
            "Keep the note short (a few sentences or a short checklist).",
            "",
            "Local crew brief:",
            local_summary.strip(),
        ]
        if context.strip():
            parts += ["", "Incident facts:", context.strip()]
        return "\n".join(parts)

    if kind == "priority":
        parts = [
            "Rewrite this AquaWatch crew priority brief for a non-technical reader: "
            "which areas to visit first and why.",
            "Rules: use only the facts and numbers given.",
            "Do not invent metrics, water savings, or NWC endorsement.",
            "Do not say leaks are confirmed — a warning means investigate.",
            "Keep the answer short (a few sentences).",
            "",
            "Local priority brief:",
            local_summary.strip(),
        ]
        if context.strip():
            parts += ["", "Optional context:", context.strip()]
        return "\n".join(parts)

    if kind == "investigation":
        parts = [
            "Rewrite this AquaWatch investigation brief for a non-technical crew.",
            "Put the visit order first (which areas to check first), then a short why-each-warning section.",
            "Rules: use only the facts and numbers given.",
            "Do not invent metrics, water savings, or NWC endorsement.",
            "Do not diagnose a leak or say a leak is confirmed — a warning means investigate.",
            "Do not add or drop warnings; only explain what AquaWatch already reported.",
            "Keep the answer short and practical.",
            "",
            "Local investigation brief:",
            local_summary.strip(),
        ]
        if context.strip():
            parts += ["", "Optional context:", context.strip()]
        return "\n".join(parts)

    kind_label = {
        "comparison": "the detection scorecard",
        "incident": "one investigation warning",
        "evaluate": "the evaluation report",
        "battledim": "the BattLeDIM benchmark results",
    }.get(kind, kind)
    fact_label = {
        "comparison": "Scorecard facts",
        "evaluate": "Scorecard facts",
        "battledim": "Scorecard facts (zone-inflow; not the official BattLeDIM leaderboard)",
        "incident": "Incident facts",
        "priority": "Optional context",
        "investigation": "Optional context",
    }.get(kind, "Optional context")

    parts = [
        f"Rewrite this AquaWatch plain-language summary of {kind_label} for a non-technical reader.",
        "Rules: use only the facts and numbers in the summary (and optional context).",
        "Do not invent metrics, water savings, or NWC endorsement.",
        "Keep that a warning means investigate, not leak confirmed.",
        "Keep the answer short (a few sentences).",
        "",
        "Local summary:",
        local_summary.strip(),
    ]
    if context.strip():
        parts += ["", f"{fact_label}:", context.strip()]
    return "\n".join(parts)


__all__ = [
    "DISCLAIMER",
    "crew_brief",
    "explain_prompt",
    "incident_facts",
    "investigation_brief",
    "priority_brief",
    "scorecard_facts",
    "summarize_comparison",
    "summarize_incident",
]
