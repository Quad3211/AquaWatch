"""The plain-English AI-vs-rule verdict must weigh false alarms, not just leaks caught."""

from __future__ import annotations

import pandas as pd

from aquawatch.metrics import ai_vs_rule_headline


def _table(
    ai_caught: int, rule_caught: int, ai_fa: float, rule_fa: float, wide_ci: bool = True
) -> pd.DataFrame:
    lo, hi = (0.5, 1.0) if wide_ci else (None, None)

    def row(name: str, caught: int, fa: float, ci: tuple[float | None, float | None]) -> dict:
        return {
            "method": name,
            "events_detected": caught,
            "events_total": 21,
            "false_alarms_per_zone_week": fa,
            "event_recall_ci_low": ci[0],
            "event_recall_ci_high": ci[1],
        }

    rule_ci = (lo, hi) if wide_ci else (0.9, 1.0)
    ai_ci = (lo, hi) if wide_ci else (0.1, 0.3)
    return pd.DataFrame(
        [
            row("Isolation Forest", ai_caught, ai_fa, ai_ci),
            row("Flow + pressure rule", rule_caught, rule_fa, rule_ci),
        ]
    )


def test_fewer_leaks_and_more_false_alarms_is_a_loss_even_when_cis_overlap():
    # The real simulated numbers (26 Nov 2026): 18 vs 19 caught, 0.9 vs 0.4 false alarms.
    text = ai_vs_rule_headline(_table(18, 19, 0.9, 0.4))
    assert text.startswith("The AI did not beat the simple rule")
    assert "0.9 vs 0.4" in text
    assert "could be chance" in text


def test_ai_wins_when_better_on_both():
    text = ai_vs_rule_headline(_table(20, 19, 0.3, 0.4, wide_ci=False))
    assert text.startswith("The AI beat the simple rule")
    assert "could be chance" not in text


def test_same_leaks_more_false_alarms_is_a_loss():
    assert ai_vs_rule_headline(_table(19, 19, 0.9, 0.4)).startswith("The AI did not beat")


def test_trade_off_is_called_a_trade_off():
    assert ai_vs_rule_headline(_table(20, 19, 0.9, 0.4)).startswith("Neither wins outright")


def test_tie():
    assert ai_vs_rule_headline(_table(19, 19, 0.42, 0.40)).startswith("The AI and the simple rule tied")


def test_missing_methods():
    table = pd.DataFrame([{"method": "Isolation Forest"}])
    assert ai_vs_rule_headline(table).startswith("Not enough methods")
