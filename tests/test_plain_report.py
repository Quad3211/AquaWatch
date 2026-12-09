"""Local plain-language report helpers (no Cursor / LLM)."""

from __future__ import annotations

import pandas as pd

from aquawatch.metrics import RANDOM_NAME
from aquawatch.plain_report import (
    DISCLAIMER,
    crew_brief,
    explain_prompt,
    incident_facts,
    investigation_brief,
    priority_brief,
    scorecard_facts,
    summarize_comparison,
    summarize_incident,
)


def _comparison_table() -> pd.DataFrame:
    """Minimal compare_methods-shaped table for summariser tests."""
    rows = []
    for method, caught, false_ep, alarms, density in (
        ("Isolation Forest", 18, 39, 167, 3.9),
        ("Flow + pressure rule", 19, 17, 154, 3.6),
        (RANDOM_NAME, 18, 126, 161, 3.8),
        ("Vote (k of 4)", 21, 22, 46, 1.1),
    ):
        rows.append(
            {
                "method": method,
                "events_detected": caught,
                "events_total": 21,
                "alarm_episodes": alarms,
                "false_episodes": false_ep,
                "repeat_episodes": 0,
                "false_alarms_per_zone_week": false_ep / 43.0,
                "alarm_episodes_per_zone_week": density,
                "median_hours_to_detect": 6.0,
                "event_recall_ci_low": 0.5,
                "event_recall_ci_high": 0.95,
                "episode_precision_ci_low": 0.5,
                "episode_precision_ci_high": 0.9,
            }
        )
    return pd.DataFrame(rows)


def _incident_row() -> dict:
    return {
        "priority": 1,
        "zone": "Zone 02",
        "start": pd.Timestamp("2026-08-01 03:00"),
        "hours": 11,
        "est_volume_lost_m3": 120.4,
        "reason": "Up to 29% more water than normal went into this area, over 11 hours.",
        "next_step": "First check that the area's meter is working properly.",
        "status": "New",
    }


def test_summarize_comparison_includes_verdict_and_disclaimer():
    text = summarize_comparison(_comparison_table())
    assert "Isolation Forest" in text or "AI" in text
    assert "Flow + pressure" in text or "simple" in text.lower() or "rule" in text.lower()
    assert DISCLAIMER in text
    assert "investigate" in text.lower()


def test_summarize_comparison_empty():
    text = summarize_comparison(pd.DataFrame())
    assert DISCLAIMER in text


def test_summarize_incident_crew_paragraph():
    text = summarize_incident(_incident_row(), volume_unit="m³")
    assert "Zone 02" in text
    assert "11 hour" in text
    assert "120" in text
    assert "29%" in text
    assert DISCLAIMER in text


def test_incident_facts_structured_lines():
    text = incident_facts(_incident_row(), method="Flow + pressure rule", volume_unit="m³")
    assert "Warning #1" in text
    assert "Zone 02" in text
    assert "120" in text
    assert "Flow + pressure rule" in text
    assert "29%" in text
    assert "simulated_leak" not in text.lower()


def test_crew_brief_checklist_and_disclaimer():
    text = crew_brief(_incident_row(), method="Flow + pressure rule", volume_unit="m³")
    assert "Crew brief" in text
    assert "Zone 02" in text
    assert "acoustic" in text.lower()
    assert "meter" in text.lower()
    assert "120" in text
    assert DISCLAIMER in text
    assert "confirmed" in text.lower()


def test_scorecard_facts_includes_key_methods():
    text = scorecard_facts(
        _comparison_table(),
        method="Flow + pressure rule",
        dataset="Simulated network",
        window="31 Jul 2026 to 28 Sep 2026",
    )
    assert "Isolation Forest" in text
    assert "Flow + pressure rule" in text
    assert "18 of 21" in text
    assert "19 of 21" in text
    assert "Simulated network" in text
    assert "false/zone-week" in text


def test_explain_prompt_forbids_inventing_numbers():
    prompt = explain_prompt("incident", "Warning #1 in Zone 01 lasted 2 hours.", "Method: CUSUM")
    assert "do not invent" in prompt.lower() or "Do not invent" in prompt
    assert "Warning #1" in prompt
    assert "CUSUM" in prompt
    assert "Incident facts" in prompt


def test_explain_prompt_comparison_uses_scorecard_label():
    prompt = explain_prompt("comparison", "AI vs rule summary.", "Isolation Forest: 18 of 21")
    assert "Scorecard facts" in prompt
    assert "do not invent" in prompt.lower()


def test_explain_prompt_crew_forbids_diagnosing_leak():
    prompt = explain_prompt(
        "crew",
        "Crew brief — Warning #1 in Zone 02.",
        "Area: Zone 02\nEstimated extra water: 120 m³",
    )
    assert "job note" in prompt.lower() or "crew" in prompt.lower()
    assert "do not invent" in prompt.lower()
    assert "confirmed" in prompt.lower() or "diagnose" in prompt.lower()
    assert "Zone 02" in prompt
    assert "Incident facts" in prompt


def test_priority_brief_orders_by_volume_and_marks_quiet_zones():
    by_zone = pd.DataFrame(
        {
            "zone": ["Zone 02", "Zone 01"],
            "volume": [10.0, 100.0],
            "incidents": [1, 3],
        }
    )
    text = priority_brief(by_zone, all_zones=["Zone 01", "Zone 02", "Zone 03"])
    assert "Go first" in text and "Zone 01" in text
    assert text.index("Zone 01") < text.index("Zone 02")
    assert "Looks normal" in text and "Zone 03" in text
    assert "investigate" in text.lower()
    assert DISCLAIMER in text


def test_priority_brief_empty_window():
    text = priority_brief(pd.DataFrame(), all_zones=["Zone 01"])
    assert "No warnings" in text
    assert DISCLAIMER in text


def test_explain_prompt_priority_and_battledim():
    prio = explain_prompt("priority", "Go first — Zone 01.", "Warnings: 3")
    assert "priority" in prio.lower()
    assert "do not invent" in prio.lower()
    battledim = explain_prompt(
        "battledim",
        "CUSUM caught 5 of 8 events.",
        "Scorecard facts: zone-inflow; not the official BattLeDIM leaderboard",
    )
    assert "BattLeDIM" in battledim
    assert "leaderboard" in battledim.lower()
    assert "do not invent" in battledim.lower()


def test_investigation_brief_orders_zones_and_includes_why_stats():
    by_zone = pd.DataFrame(
        {
            "zone": ["Zone 02", "Zone 01"],
            "volume": [10.0, 200.0],
            "incidents": [1, 2],
        }
    )
    incidents = pd.DataFrame(
        {
            "priority": [1, 2],
            "zone": ["Zone 01", "Zone 02"],
            "start": [pd.Timestamp("2026-08-01 03:00"), pd.Timestamp("2026-08-02 04:00")],
            "end": [pd.Timestamp("2026-08-01 08:00"), pd.Timestamp("2026-08-02 06:00")],
            "hours": [6, 3],
            "est_volume_lost_m³": [200.0, 10.0],
            "peak_flow_rise": [0.29, 0.12],
            "pressure_change_m": [-1.5, -0.2],
            "reason": ["Up to 29% more water than normal.", "Unusual pattern."],
            "next_step": ["Check the meter.", "Check the meter."],
            "status": ["New: verify", "New: verify"],
        }
    )
    text = investigation_brief(
        incidents,
        by_zone,
        method="Flow + pressure rule",
        top_n=2,
        volume_unit="m³",
        volume_col="est_volume_lost_m³",
        all_zones=["Zone 01", "Zone 02", "Zone 03"],
        pressure_unit="m",
    )
    assert "Go first" in text and "Zone 01" in text
    assert text.index("Zone 01") < text.index("Zone 02")
    assert "Looks normal" in text and "Zone 03" in text
    assert "Why the top warnings" in text
    assert "Peak flow above normal" in text and "29%" in text
    assert "Mean pressure change" in text
    assert "Flow + pressure rule" in text
    assert DISCLAIMER in text


def test_investigation_brief_empty_incidents():
    text = investigation_brief(
        pd.DataFrame(),
        pd.DataFrame(),
        all_zones=["Zone 01"],
    )
    assert "No warnings" in text or "nothing to send" in text.lower()
    assert DISCLAIMER in text


def test_investigation_brief_enriches_from_scored_when_columns_missing():
    incidents = pd.DataFrame(
        {
            "priority": [1],
            "zone": ["Zone 01"],
            "start": [pd.Timestamp("2026-08-01 00:00")],
            "end": [pd.Timestamp("2026-08-01 02:00")],
            "hours": [3],
            "est_volume_lost_m³": [50.0],
            "reason": ["Unusual pattern."],
        }
    )
    scored = pd.DataFrame(
        {
            "zone": ["Zone 01", "Zone 01", "Zone 01"],
            "timestamp": pd.date_range("2026-08-01", periods=3, freq="h"),
            "flow_rel_dev": [0.1, 0.4, 0.2],
            "pressure_dev": [-1.0, -2.0, -1.5],
        }
    )
    by_zone = pd.DataFrame({"zone": ["Zone 01"], "volume": [50.0], "incidents": [1]})
    text = investigation_brief(
        incidents,
        by_zone,
        scored=scored,
        volume_col="est_volume_lost_m³",
        pressure_unit="m",
    )
    assert "Peak flow above normal" in text and "40%" in text
    assert "Mean pressure change" in text


def test_explain_prompt_investigation_forbids_inventing_and_confirming():
    prompt = explain_prompt(
        "investigation",
        "Go first — Zone 01. Why: peak flow 29% above normal.",
        "Method: CUSUM",
    )
    assert "investigation" in prompt.lower()
    assert "visit order" in prompt.lower() or "which areas" in prompt.lower()
    assert "do not invent" in prompt.lower()
    assert "confirmed" in prompt.lower() or "investigate" in prompt.lower()
    assert "add or drop" in prompt.lower()
