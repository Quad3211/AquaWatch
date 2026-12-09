"""Evaluation report: compare every detector on one dataset (`aquawatch evaluate`).

Owner: Nicholas Smalling

The data is simulated. Training never reads the labels; they are used only to
score the held-out window. Results are reported per leak event, with exact 95%
confidence intervals and a same-budget random baseline.
"""

from __future__ import annotations

import sys

import pandas as pd

from aquawatch import config
from aquawatch.data_loader import chronological_split, load_sensor_csv
from aquawatch.domain import RunInfo
from aquawatch.metrics import (
    METHODS,
    compare_methods,
    detection_by_leak_size,
    event_scores,
    format_comparison,
    true_events,
)
from aquawatch.pipeline import score_all_methods
from aquawatch.settings import get_settings

# name -> (readings CSV, events CSV, events are the ground truth?). Cutoffs and the
# detection window come from the settings ([datasets.<name>]).
DATASETS = {
    "demo": (config.DEMO_CSV, None, False),
    "simulated": (config.SIM_CSV, config.SIM_EVENTS_CSV, False),
    "intermittent": (config.SIM_INTERMITTENT_CSV, config.SIM_INTERMITTENT_EVENTS_CSV, False),
    "battledim": (config.BATTLEDIM_CSV, config.BATTLEDIM_EVENTS_CSV, True),
    "leakdb": (config.LEAKDB_CSV, config.LEAKDB_EVENTS_CSV, True),
    # Real DMA readings, no published leak labels — alarm density only.
    "halifax": (config.HALIFAX_CSV, None, False),
}


def by_supply_type(
    scored: pd.DataFrame, events: pd.DataFrame | None, detect_within: float | None
) -> pd.DataFrame | None:
    """Leaks caught and false alarms per detector, for intermittent vs continuous zones.

    Returns None when no zone had a supply cut.
    """
    if "supply_off" not in scored.columns or not scored["supply_off"].any():
        return None
    intermittent = set(scored.loc[scored["supply_off"], "zone"])
    rows = []
    for label, zones in (
        ("intermittent", intermittent),
        ("continuous", set(scored["zone"]) - intermittent),
    ):
        part = scored[scored["zone"].isin(zones)]
        if part.empty:
            continue
        for name, col in METHODS.items():
            stats = event_scores(part, col, events=events, detect_within_hours=detect_within)
            rows.append(
                {
                    "zones": f"{label} ({len(zones)})",
                    "method": name,
                    "leaks caught": f"{stats['events_detected']}/{stats['events_total']}",
                    "false alarms per zone-week": f"{stats['false_alarms_per_zone_week']:.2f}",
                }
            )
    return pd.DataFrame(rows)


def evaluate(
    dataset: str = "demo",
    cutoff: str | None = None,
    profile: str | None = None,
    detect_within: float | None = None,
    *,
    explain: bool = False,
) -> None:
    """Score every detector on one dataset and print the event-level comparison."""
    from aquawatch.plain_report import scorecard_facts, summarize_comparison

    profile = profile or get_settings().profile.by
    override_window = detect_within

    settings = get_settings()
    path, events_path, events_are_truth = DATASETS[dataset]
    default_cutoff = settings.dataset(dataset).cutoff
    # Detection window: the --detect-within value if given, else the dataset's
    # setting (only BattLeDIM sets one by default; None = no limit).
    dataset_window = settings.dataset(dataset).detect_within_hours
    detect_within = override_window if override_window is not None else dataset_window
    cutoff = cutoff or default_cutoff
    if not path.exists():
        if dataset == "battledim":
            hint = "Run `aquawatch battledim fetch`, then `aquawatch battledim prepare`."
        elif dataset == "leakdb":
            hint = "Run `aquawatch leakdb fetch`, then `aquawatch leakdb prepare`."
        elif dataset == "halifax":
            hint = "Run `aquawatch halifax fetch`, then `aquawatch halifax prepare`."
        else:
            hint = "Check the dataset path and that the CSV has been generated."
        sys.exit(f"{path} not found. {hint}")
    events = pd.read_csv(events_path, parse_dates=["start", "end"]) if events_path else None
    df = load_sensor_csv(path)
    train, test = chronological_split(df, cutoff)
    scored = score_all_methods(train, test, profile_by=profile)
    truth = events if events_are_truth else None
    raw_table = compare_methods(scored, events=truth, detect_within_hours=detect_within)
    table = format_comparison(raw_table)

    run = RunInfo.create(dataset, test["timestamp"].min(), test["timestamp"].max(), settings.fingerprint())
    print(f"Run {run.run_id} | dataset: {dataset} ({path.name}) | expected-flow profile: {profile}")
    print(f"Settings fingerprint: {run.settings_fingerprint} | code version: {run.code_version}")
    print(f"Rows: {len(df):,} | training window: {len(train):,} rows | held out from {cutoff}: {len(test):,}")
    if dataset == "halifax":
        print(
            "No published leak labels for this pack — scorecard is alarm density only "
            "(false alarms per zone-week). Do not read 'leaks caught' as real-world accuracy."
        )
    elif events_are_truth and events is not None:
        new = events[(events["start"] >= scored["timestamp"].min())]
        print(
            f"Leaks starting in the test window: {len(new)} (an alarm must come within "
            f"{detect_within} h of a leak's start to count; later alarms on it are repeats)"
        )
    else:
        print(f"Held-out injected leak events: {len(true_events(scored))}")
        if detect_within is not None:
            print(f"A leak counts as caught only if an alarm comes within {detect_within:g} h of its start.")
    suspect, dead = int(scored["sensor_suspect"].sum()), int(scored["sensor_dead"].sum())
    if suspect:
        print(
            f"Sensor health: {suspect:,} readings look like a sensor fault (flat-lined, zero or no "
            f"baseline); no leak alarms were raised on the {dead:,} dead ones."
        )
    print(f"Held-out injected anomaly readings: {int(test['simulated_leak_label'].sum())}")
    print()
    print(table.to_string(index=False))
    supply_breakdown = by_supply_type(scored, truth, detect_within)
    if supply_breakdown is not None:
        print()
        print("By supply type (zones with any supply cut vs continuous supply):")
        print(supply_breakdown.to_string(index=False))

    if events is not None:
        sizes = detection_by_leak_size(
            scored,
            METHODS,
            events,
            use_events_as_truth=events_are_truth,
            detect_within_hours=detect_within,
        )
        print("\nLeak events caught, by leak size:")
        print(sizes.to_string(index=False))

    if dataset == "halifax":
        print(
            "\nInterpretation: public real DMA flow/pressure (Halifax Water via 4TU), "
            "not NWC telemetry and not a labelled leak benchmark."
            "\nUse false-alarms-per-zone-week to judge crew load; alarms still mean investigate."
        )
    else:
        print(
            "\nInterpretation: results on deliberately simulated scenarios, not real utility data."
            "\nWhere events are few, the confidence intervals are wide; do not read small differences"
            " as real."
        )
    plain = summarize_comparison(
        raw_table,
        disclaimer=(
            "These results use public real DMA readings with no leak labels "
            "(alarm density only). A warning means investigate this pattern, "
            "not that a leak is confirmed."
            if dataset == "halifax"
            else None
        ),
    )
    print("\nPlain-language summary:")
    print(plain)
    if explain:
        from aquawatch import assistant

        facts = scorecard_facts(
            raw_table,
            dataset=dataset,
            window=f"held out from {cutoff}; profile={profile}",
        )
        if dataset == "battledim":
            explain_kind = "battledim"
            facts = (
                facts + "\nNote: AquaWatch scores zone-inflow patterns on prepared BattLeDIM data; "
                "this is not the official BattLeDIM leaderboard."
            )
        elif dataset == "leakdb":
            explain_kind = "evaluate"
            facts = (
                facts + "\nNote: AquaWatch scores network-aggregate LeakDB (Hanoi) patterns with its "
                "own detectors; this is not the LeakDB MATLAB scoring algorithm."
            )
        elif dataset == "halifax":
            explain_kind = "evaluate"
            facts = (
                facts + "\nNote: Halifax DMA1 has no published leak labels; report alarm density only. "
                "Not NWC data; an alert still means investigate, not leak confirmed."
            )
        else:
            explain_kind = "evaluate"
        if not assistant.has_key():
            print(
                "\n--explain skipped: no Grok API key "
                "(set GROK_API_KEY or add it to .env). Local summary above still applies."
            )
        else:
            print("\nAI rewrite (--explain):")
            reply = assistant.explain(
                plain,
                context=facts,
                kind=explain_kind,
            )
            print(reply.text if reply.ok else f"(explain failed) {reply.text}")


def evaluate_walk_forward(
    dataset: str = "simulated",
    profile: str | None = None,
    detect_within: float | None = None,
    budget: float | None = None,
    train_days: int | None = None,
    val_days: int | None = None,
    test_days: int | None = None,
    step_days: int | None = None,
) -> None:
    """Walk-forward evaluation with label-free, budget-tuned thresholds (build guide B1)."""
    from aquawatch.walkforward import format_pooled, run_walk_forward

    settings = get_settings()
    profile = profile or settings.profile.by
    path, events_path, events_are_truth = DATASETS[dataset]
    if not path.exists():
        if dataset == "battledim":
            hint = "Run `aquawatch battledim fetch`, then `aquawatch battledim prepare`."
        elif dataset == "leakdb":
            hint = "Run `aquawatch leakdb fetch`, then `aquawatch leakdb prepare`."
        elif dataset == "halifax":
            hint = "Run `aquawatch halifax fetch`, then `aquawatch halifax prepare`."
        else:
            hint = "Check the dataset path."
        sys.exit(f"{path} not found. {hint}")
    window = detect_within if detect_within is not None else settings.dataset(dataset).detect_within_hours
    events = (
        pd.read_csv(events_path, parse_dates=["start", "end"]) if events_are_truth and events_path else None
    )
    df = load_sensor_csv(path)
    per_fold, pooled, folds = run_walk_forward(
        df,
        profile_by=profile,
        events=events,
        detect_within=window,
        train_days=train_days,
        val_days=val_days,
        test_days=test_days,
        step_days=step_days,
        budget=budget,
    )
    cfg = settings.walk_forward
    budget = cfg.alarm_budget_per_zone_week if budget is None else budget
    run = RunInfo.create(dataset, folds[0].test_start, folds[-1].test_end, settings.fingerprint())
    print(
        f"Run {run.run_id} | walk-forward | dataset: {dataset} ({path.name}) | "
        f"expected-flow profile: {profile}"
    )
    print(f"Settings fingerprint: {run.settings_fingerprint} | code version: {run.code_version}")
    print(
        f"{len(folds)} folds: train from {folds[0].train_start.date()}, then validation "
        f"{val_days or cfg.val_days} days + test {test_days or cfg.test_days} days, "
        f"moving {step_days or cfg.step_days} days each fold "
        f"(first test {folds[0].test_start.date()}, last ends {folds[-1].test_end.date()})."
    )
    print(
        f"Thresholds tuned on each validation window without labels: the most sensitive threshold "
        f"with at most {budget:g} alarm(s) per zone-week. "
        "'default' = the fixed thresholds in configs/default.toml."
    )
    if window is not None:
        print(f"A leak counts as caught only if an alarm starts within {window:g} h of it.")
    print()
    print(format_pooled(pooled).to_string(index=False))
    print(
        "\nPooled over all test windows. Each test window is unseen by training and by threshold tuning."
        "\nResults on simulated scenarios, not real utility data."
    )
    from aquawatch.plain_report import DISCLAIMER

    print(
        "\nPlain-language summary:\n"
        "Walk-forward pools several held-out folds; read leaks caught and false alarms per "
        "zone-week together, and prefer methods that beat the random baseline. "
        f"{DISCLAIMER}"
    )


def ablation(dataset: str = "simulated", budget: float | None = None, profile: str | None = None) -> None:
    """Walk-forward ablation: does each added ingredient (pressure, persistence, voting) help?"""
    from aquawatch.walkforward import ablation_detectors, format_pooled, run_walk_forward

    settings = get_settings()
    path, _events_path, _truth = DATASETS[dataset]
    df = load_sensor_csv(path)
    _per_fold, pooled, folds = run_walk_forward(
        df, profile_by=profile, budget=budget, detector_classes=ablation_detectors()
    )
    budget = settings.walk_forward.alarm_budget_per_zone_week if budget is None else budget
    print(f"Ablation on {dataset}: walk-forward, {len(folds)} folds, thresholds tuned to {budget:g} alarm(s)")
    print("per zone-week without labels. Rows add one ingredient at a time:")
    print("  Isolation Forest (flow only) -> + pressure (the standard Isolation Forest) -> + persistence;")
    print(
        "  CUSUM on flow for reference; Vote = 2 of {flow + pressure, night flow, CUSUM, Isolation Forest}.\n"
    )
    print(format_pooled(pooled).to_string(index=False))
