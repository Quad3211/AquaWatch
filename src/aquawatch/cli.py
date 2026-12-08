"""The `aquawatch` command line.

    aquawatch evaluate [--dataset demo|simulated|battledim|leakdb|halifax] [--profile ...] [--cutoff ...]
    aquawatch ablation [--dataset simulated|intermittent]   # which ingredients help?
    aquawatch train                     # save Isolation Forest + precomputed demo scores to models/
    aquawatch demo prepare|check        # precompute scored tables / AppTest safety check
    aquawatch simulate [--days --seed --out]   # needs WNTR (Python <= 3.13)
    aquawatch sizing simulate|analyse   # DMA sizing study (simulate needs WNTR)
    aquawatch battledim fetch|prepare   # download + convert the BattLeDIM benchmark
    aquawatch leakdb fetch|prepare      # download + convert LeakDB Hanoi demo pack
    aquawatch halifax fetch|prepare     # download + convert Halifax DMA1 (4TU; no leak labels)
    aquawatch nrw                       # IWA NRW / UARL / ILI planning metrics (illustrative)
    aquawatch ldim                      # LDIM-compatible run (BattLeDIM or LeakDB when prepared)
    aquawatch config                    # show effective settings + fingerprint
    aquawatch db | ingest | replay | score | status   # operational store and scoring job
    aquawatch incidents list|show|ack|check|close     # crew workflow (build guide D1)
    aquawatch serve [--host --port --db]              # read-only REST API (needs the [api] extra)

Heavy imports happen inside each command, so `aquawatch --help` stays fast and
commands that need optional packages (WNTR) only fail when actually used.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from aquawatch.settings import PROFILE_CHOICES

if TYPE_CHECKING:
    from aquawatch.repository import Database


def _iso_datetime(value: str) -> str:
    """argparse type: 'YYYY-MM-DD' or 'YYYY-MM-DD HH:MM'."""
    try:
        dt.datetime.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"{value!r} is not a date/time; use YYYY-MM-DD or 'YYYY-MM-DD HH:MM'"
        ) from None
    return value


def _iso_date(value: str) -> str:
    """argparse type: a YYYY-MM-DD date (rejected with a clear message otherwise)."""
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        message = f"{value!r} is not a date; use YYYY-MM-DD, e.g. 2026-07-31"
        raise argparse.ArgumentTypeError(message) from None
    return value


def _evaluate(args: argparse.Namespace) -> int:
    from aquawatch.report import evaluate, evaluate_walk_forward

    if args.protocol == "walk-forward":
        evaluate_walk_forward(
            args.dataset,
            profile=args.profile,
            detect_within=args.detect_within,
            budget=args.budget,
            train_days=args.train_days,
            val_days=args.val_days,
            test_days=args.test_days,
            step_days=args.step_days,
        )
        return 0
    evaluate(
        args.dataset,
        cutoff=args.cutoff,
        profile=args.profile,
        detect_within=args.detect_within,
        explain=getattr(args, "explain", False),
    )
    return 0


def _open_db(args: argparse.Namespace) -> Database:
    from aquawatch.repository import Database

    return Database(args.db)


def _db(args: argparse.Namespace) -> int:
    with _open_db(args) as db:
        print(f"Store: {db.path} (schema version {db.schema_version()})")
    return 0


def _ingest(args: argparse.Namespace) -> int:
    from aquawatch.ingest import ingest_file

    with _open_db(args) as db:
        for path in args.paths:
            files = sorted(path.glob("*.csv")) if path.is_dir() else [path]
            for file in files:
                r = ingest_file(db, file)
                print(
                    f"{r.source}: {r.rows:,} readings ({r.new_rows:,} new), "
                    f"{r.new_issues} new data-quality issues"
                )
    return 0


def _replay(args: argparse.Namespace) -> int:
    from aquawatch.ingest import replay

    with _open_db(args) as db:
        r = replay(db, args.dataset, until=args.until, hours=args.hours)
        end = db.conn.execute("SELECT MAX(ts) FROM readings").fetchone()[0]
        print(f"{r.source}: {r.new_rows:,} new readings (store now ends at {end})")
    return 0


def _score(args: argparse.Namespace) -> int:
    from aquawatch.scoring import score_new_hours

    with _open_db(args) as db:
        r = score_new_hours(db, args.detector)
        if r.nothing_new:
            print(f"{r.detector}: nothing new to score.")
            return 0
        print(
            f"{r.detector}: scored {r.hours_scored:,} readings from {r.window_start} to {r.window_end}; "
            f"{r.alarm_hours} alarm hours; incidents: {r.incidents_created} new, "
            f"{r.incidents_updated} updated (run {r.run_id})"
        )
    return 0


def _serve(args: argparse.Namespace) -> int:
    """Run the read-only REST API (build guide D2). Local only unless --host says otherwise."""
    try:
        import uvicorn

        from aquawatch import api
    except ImportError:
        print('The API needs the optional extra: pip install -e ".[api]"', file=sys.stderr)
        return 1
    if args.db is not None:
        api.DB_PATH = args.db
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print(
            f"Warning: serving on {args.host} makes the API reachable from other computers, "
            "and it has no logins. Only do this inside a container or a trusted network.",
            file=sys.stderr,
        )
    print(f"AquaWatch API on http://{args.host}:{args.port}  (docs: /docs, health: /health)")
    uvicorn.run(api.app, host=args.host, port=args.port, log_level="info")
    return 0


def _status(args: argparse.Namespace) -> int:
    from aquawatch.repository import DataQualityRepo, IncidentRepo, ReadingsRepo, RunRepo

    with _open_db(args) as db:
        summary = ReadingsRepo(db).summary()
        if summary.empty:
            print(f"Store {db.path} is empty. Run `aquawatch ingest` or `aquawatch replay`.")
            return 0
        latest = pd.Timestamp(summary["last"].max())
        behind = (latest - pd.to_datetime(summary["last"])) / pd.Timedelta(hours=1)
        summary["hours_behind"] = behind.astype(int)
        print(f"Store: {db.path}")
        print()
        print("Readings per zone (hours_behind = data freshness vs the newest zone):")
        print(summary.to_string(index=False))

        incidents = IncidentRepo(db).all()
        print()
        counts = ", ".join(f"{k}: {v}" for k, v in incidents["status"].value_counts().items())
        print(f"Incidents: {len(incidents)}" + (f" ({counts})" if counts else ""))
        if len(incidents):
            top = incidents.head(5)[["zone", "start_ts", "end_ts", "hours", "est_volume", "status"]]
            print(top.round({"est_volume": 0}).to_string(index=False))

        issues = DataQualityRepo(db).all()
        print()
        print(f"Data-quality issues: {len(issues)}")
        if len(issues):
            print(issues[["zone", "kind", "start_ts", "end_ts", "detail"]].tail(5).to_string(index=False))

        runs = RunRepo(db).all()
        print()
        print("Last runs:")
        print(runs[["run_id", "kind", "detector", "data_end", "rows"]].tail(3).to_string(index=False))
    return 0


def _incidents(args: argparse.Namespace) -> int:
    from aquawatch.domain import Outcome
    from aquawatch.repository import IncidentRepo
    from aquawatch.workflow import acknowledge, close, field_check

    with _open_db(args) as db:
        repo = IncidentRepo(db)
        action = args.incidents_action
        if action == "list":
            frame = repo.all(status=args.status)
            if frame.empty:
                print("No incidents" + (f" with status={args.status}" if args.status else "") + ".")
                return 0
            cols = ["incident_id", "zone", "start_ts", "hours", "est_volume", "status", "outcome"]
            print(frame[cols].round({"est_volume": 0}).to_string(index=False))
            return 0

        incident = repo.get(args.incident_id)
        if action == "show":
            print(
                f"{incident.incident_id}  {incident.zone}  {incident.start} → {incident.end}  "
                f"({incident.hours}h)  status={incident.status.value}  "
                f"outcome={incident.outcome.value if incident.outcome else '-'}"
            )
            print(f"reason: {incident.reason}")
            events = repo.events(args.incident_id)
            if not events.empty:
                print()
                print(events[["at", "actor", "from_status", "to_status", "note"]].to_string(index=False))
            return 0

        actor = args.actor
        note = args.note or ""
        if action == "ack":
            updated = acknowledge(db, args.incident_id, actor=actor, note=note)
        elif action == "check":
            updated = field_check(db, args.incident_id, actor=actor, note=note)
        else:  # close
            updated = close(
                db,
                args.incident_id,
                outcome=Outcome(args.outcome),
                actor=actor,
                note=note,
            )
        print(
            f"{updated.incident_id}: {updated.status.value}"
            + (f" ({updated.outcome.value})" if updated.outcome else "")
        )
    return 0


def _ablation(args: argparse.Namespace) -> int:
    from aquawatch.report import ablation

    ablation(args.dataset, budget=args.budget, profile=args.profile)
    return 0


def _train(args: argparse.Namespace) -> int:
    from aquawatch.data_loader import chronological_split, load_sensor_csv
    from aquawatch.demo import prepare_all
    from aquawatch.model import fit_detector, save_model_artifacts

    train, _test = chronological_split(load_sensor_csv())
    model, profile = fit_detector(train)
    paths = save_model_artifacts(model, profile, train=train)
    for label, path in zip(("model", "profile", "metadata"), paths, strict=True):
        print(f"Saved {label + ':':10} {path}")
    if not args.skip_demo_scores:
        print("Precomputing scored held-out tables for every built-in dataset...")
        for meta in prepare_all():
            print(
                f"  {meta.dataset}: {meta.rows:,} rows -> models/demo_scored_{meta.dataset}.csv "
                f"(prepared {meta.prepared_at})"
            )
    return 0


def _demo(args: argparse.Namespace) -> int:
    if args.demo_action == "prepare":
        from aquawatch.demo import BUILTIN, prepare_dataset

        datasets = [args.dataset] if args.dataset else list(BUILTIN)
        for name in datasets:
            meta = prepare_dataset(name)
            print(
                f"{meta.dataset}: {meta.rows:,} scored rows "
                f"(sha {meta.data_sha256[:12]}…, fingerprint {meta.settings_fingerprint[:8]}…) "
                f"-> models/demo_scored_{meta.dataset}.csv"
            )
        return 0

    from aquawatch.demo_check import run_demo_check

    return run_demo_check()


def _simulate(args: argparse.Namespace) -> int:
    from aquawatch import config
    from aquawatch.simulate import SimConfig, run

    if args.scenario == "intermittent":
        # Zones 04 and 05 on irregular lock-offs (build guide B2).
        out = args.out or config.SIM_INTERMITTENT_DIR
        cfg = SimConfig(days=args.days, seed=args.seed if args.seed != 13 else 21, lockoff_zones=(3, 4))
    else:
        out = args.out or config.SIM_DIR
        cfg = SimConfig(days=args.days, seed=args.seed)
    began = time.perf_counter()
    readings, events = run(cfg)
    out.mkdir(parents=True, exist_ok=True)
    readings.to_csv(out / "aquawatch_wntr_readings.csv", index=False)
    events.to_csv(out / "aquawatch_wntr_events.csv", index=False)
    print(
        f"Simulated {cfg.days} days, {len(readings):,} readings, {len(events)} leaks "
        f"in {time.perf_counter() - began:.0f}s -> {out}"
    )
    return 0


def _sizing(args: argparse.Namespace) -> int:
    from aquawatch import sizing

    sizing.simulate() if args.step == "simulate" else sizing.analyse()
    return 0


def _battledim(args: argparse.Namespace) -> int:
    if args.step == "fetch":
        from aquawatch.battledim_fetch import fetch

        return fetch()
    from aquawatch import config
    from aquawatch.battledim import convert

    readings, events = convert(config.BATTLEDIM_DIR)
    readings.to_csv(config.BATTLEDIM_CSV, index=False)
    events.to_csv(config.BATTLEDIM_EVENTS_CSV, index=False)
    print(f"{len(readings):,} hourly readings, {len(events)} leaks -> {config.BATTLEDIM_DIR}")
    return 0


def _leakdb(args: argparse.Namespace) -> int:
    if args.step == "fetch":
        from aquawatch.leakdb_fetch import fetch

        return fetch()
    from aquawatch import config
    from aquawatch.leakdb import DEFAULT_MAX_SCENARIOS, convert, recommended_cutoff

    max_scenarios = getattr(args, "max_scenarios", None) or DEFAULT_MAX_SCENARIOS
    readings, events = convert(max_scenarios=max_scenarios)
    config.LEAKDB_DIR.mkdir(parents=True, exist_ok=True)
    readings.to_csv(config.LEAKDB_CSV, index=False)
    events.to_csv(config.LEAKDB_EVENTS_CSV, index=False)
    mid = recommended_cutoff(readings)
    print(
        f"{len(readings):,} hourly readings, {len(events)} leaks "
        f"(first {max_scenarios} scenarios) -> {config.LEAKDB_DIR}"
    )
    print(f"Suggested chronological cutoff (mid timeline): {mid}")
    print("AquaWatch detectors only — not the LeakDB MATLAB scorer.")
    return 0


def _halifax(args: argparse.Namespace) -> int:
    if args.step == "fetch":
        from aquawatch.halifax_fetch import fetch

        return fetch()
    from aquawatch import config
    from aquawatch.halifax import convert, recommended_cutoff

    readings = convert()
    config.HALIFAX_DIR.mkdir(parents=True, exist_ok=True)
    readings.to_csv(config.HALIFAX_CSV, index=False)
    mid = recommended_cutoff(readings)
    print(f"{len(readings):,} hourly readings (no leak labels) -> {config.HALIFAX_DIR}")
    print(f"Suggested chronological cutoff: {mid}")
    print("Real DMA flow/pressure from 4TU — alarm density only; not leak confirmation.")
    return 0


def _config(args: argparse.Namespace) -> int:
    import json
    from dataclasses import asdict

    from aquawatch.baseline import cusum_arl0_hours
    from aquawatch.settings import get_settings

    settings = get_settings()
    print(json.dumps(asdict(settings), indent=2, default=str))
    print(f"fingerprint: {settings.fingerprint()}")
    if args.cusum_arl0:
        arl = cusum_arl0_hours()
        print(
            f"CUSUM design ARL0 (hours to first false alarm under N(0,1), "
            f"k={settings.cusum.k}, h={settings.cusum.h}): {arl:.0f}"
        )
    return 0


def _nrw(args: argparse.Namespace) -> int:
    from aquawatch.nrw import NrwInputs, compute_nrw, demo_scenario

    if args.demo or args.system_input is None:
        result = demo_scenario()
        print("Demo scenario (illustrative volumes — not NWC data):")
    else:
        result = compute_nrw(
            NrwInputs(
                system_input_m3=args.system_input,
                billed_authorized_m3=args.billed,
                unbilled_authorized_m3=args.unbilled,
                apparent_losses_m3=args.apparent,
                Lm_km=args.mains_km,
                Nc=args.connections,
                Lp_km=args.service_km,
                P_m=args.pressure_m,
            )
        )
    print(f"  System input:     {result.system_input_m3:,.0f} m³/year")
    print(f"  Authorized use:   {result.authorized_consumption_m3:,.0f} m³/year")
    print(f"  NRW:              {result.nrw_m3:,.0f} m³/year ({result.nrw_share:.0%})")
    print(f"  Real losses:      {result.real_losses_m3:,.0f} m³/year")
    print(f"  UARL:             {result.uarl_m3_per_year:,.0f} m³/year")
    print(f"  ILI:              {result.ili:.2f}  ({result.world_bank_band})")
    print(result.note)
    return 0


def _ldim(args: argparse.Namespace) -> int:
    from aquawatch.ldim_adapter import run_ldim_benchmark

    return run_ldim_benchmark(dataset=args.dataset)


def build_parser() -> argparse.ArgumentParser:
    from aquawatch.domain import IncidentStatus, Outcome

    parser = argparse.ArgumentParser(prog="aquawatch", description="AquaWatch research prototype tools.")
    sub = parser.add_subparsers(dest="command", required=True)

    ev = sub.add_parser("evaluate", help="Compare every detector on a dataset (event-level).")
    ev.add_argument(
        "--dataset",
        choices=["demo", "simulated", "intermittent", "battledim", "leakdb", "halifax"],
        default="demo",
    )
    ev.add_argument("--cutoff", type=_iso_date, help="Override the train/test cutoff date (YYYY-MM-DD).")
    ev.add_argument(
        "--profile",
        choices=list(PROFILE_CHOICES),
        help="How expected flow is looked up (default: [profile] by in configs/default.toml). "
        "'rolling' = median of the previous rolling_days days, updated over time; "
        "'forecast' = learned gradient-boosting forecast of normal (docs/FORECAST.md).",
    )
    ev.add_argument(
        "--detect-within",
        type=float,
        help="Count a leak as caught only if an alarm starts within this many hours of it "
        "(default: no limit, or [datasets.<name>] detect_within_hours).",
    )
    ev.add_argument(
        "--protocol",
        choices=["split", "walk-forward"],
        default="split",
        help="'split': one train/test cutoff (default). 'walk-forward': repeated folds with thresholds "
        "tuned on a validation window to an alarm budget ([walk_forward] in configs/default.toml).",
    )
    ev.add_argument("--budget", type=float, help="Walk-forward: alarms per zone-week the tuning may allow.")
    ev.add_argument(
        "--train-days", type=int, help="Walk-forward: days of data before the first validation window."
    )
    ev.add_argument("--val-days", type=int, help="Walk-forward: validation window length in days.")
    ev.add_argument("--test-days", type=int, help="Walk-forward: test window length in days.")
    ev.add_argument("--step-days", type=int, help="Walk-forward: how far each fold moves forward, in days.")
    ev.add_argument(
        "--explain",
        action="store_true",
        help="After the local plain-language summary, optionally rewrite it with Grok + RAG "
        "(needs GROK_API_KEY; ignored for walk-forward).",
    )
    ev.set_defaults(func=_evaluate)

    ab = sub.add_parser("ablation", help="Walk-forward ablation: does pressure, persistence or voting help?")
    ab.add_argument("--dataset", choices=["simulated", "intermittent"], default="simulated")
    ab.add_argument("--budget", type=float, help="Alarms per zone-week the threshold tuning may allow.")
    ab.add_argument("--profile", choices=list(PROFILE_CHOICES))
    ab.set_defaults(func=_ablation)

    tr = sub.add_parser(
        "train",
        help="Save Isolation Forest artifacts and precomputed demo scores under models/.",
    )
    tr.add_argument(
        "--skip-demo-scores",
        action="store_true",
        help="Only write the Isolation Forest skops/profile (skip scored CSVs).",
    )
    tr.set_defaults(func=_train)

    dem = sub.add_parser("demo", help="Prepare offline demo scores or run the AppTest safety check.")
    dem_sub = dem.add_subparsers(dest="demo_action", required=True)
    dem_prep = dem_sub.add_parser(
        "prepare", help="Score every built-in dataset into models/demo_scored_*.csv."
    )
    dem_prep.add_argument("--dataset", choices=["simulated", "intermittent", "demo"])
    dem_prep.set_defaults(func=_demo)
    dem_chk = dem_sub.add_parser("check", help="Fresh-clone / presentation-laptop AppTest safety check.")
    dem_chk.set_defaults(func=_demo)

    si = sub.add_parser("simulate", help="Regenerate data/simulated/ with WNTR (needs Python <= 3.13).")
    si.add_argument("--days", type=int, default=120)
    si.add_argument("--seed", type=int, default=13)
    si.add_argument("--out", type=Path, help="Output folder (default data/simulated[/intermittent]).")
    si.add_argument(
        "--scenario",
        choices=["standard", "intermittent"],
        default="standard",
        help="'intermittent': zones 04 and 05 get irregular supply lock-offs with refill surges.",
    )
    si.set_defaults(func=_simulate)

    sz = sub.add_parser("sizing", help="DMA sizing study (docs/DMA_SIZING.md).")
    sz.add_argument("step", choices=["simulate", "analyse"])
    sz.set_defaults(func=_sizing)

    db_help = "SQLite store to use (default [database] path in configs/default.toml)."

    dbp = sub.add_parser("db", help="Create or migrate the operational store.")
    dbp.add_argument("--db", type=Path, help=db_help)
    dbp.set_defaults(func=_db)

    ing = sub.add_parser("ingest", help="Validate and load CSV exports (files or folders) into the store.")
    ing.add_argument("paths", nargs="+", type=Path)
    ing.add_argument("--db", type=Path, help=db_help)
    ing.set_defaults(func=_ingest)

    rp = sub.add_parser("replay", help="Feed a simulated dataset into the store as a fake live feed.")
    rp.add_argument("--dataset", choices=["simulated", "intermittent"], default="simulated")
    when = rp.add_mutually_exclusive_group(required=True)
    when.add_argument("--until", type=_iso_datetime, help="Load everything up to this time.")
    when.add_argument("--hours", type=int, help="Load this many more hours after what the store holds.")
    rp.add_argument("--db", type=Path, help=db_help)
    rp.set_defaults(func=_replay)

    sc = sub.add_parser("score", help="Score new hours in the store and update incidents (run hourly).")
    sc.add_argument("--detector", help="Detector name (default [scoring] detector).")
    sc.add_argument("--db", type=Path, help=db_help)
    sc.set_defaults(func=_score)

    stp = sub.add_parser("status", help="Data freshness, incidents, data-quality issues and recent runs.")
    stp.add_argument("--db", type=Path, help=db_help)
    stp.set_defaults(func=_status)

    srv = sub.add_parser("serve", help='Run the read-only REST API (needs: pip install -e ".[api]").')
    srv.add_argument(
        "--host", default="127.0.0.1", help="Address to listen on (default: this computer only)."
    )
    srv.add_argument("--port", type=int, default=8000)
    srv.add_argument("--db", type=Path, help=db_help)
    srv.set_defaults(func=_serve)

    inc = sub.add_parser("incidents", help="List and advance incidents through the crew workflow (D1).")
    inc_sub = inc.add_subparsers(dest="incidents_action", required=True)
    inc_list = inc_sub.add_parser("list", help="List incidents (optional --status filter).")
    inc_list.add_argument("--status", choices=[s.value for s in IncidentStatus])
    inc_list.add_argument("--db", type=Path, help=db_help)
    inc_list.set_defaults(func=_incidents)

    for name, help_text in (
        ("show", "Show one incident and its audit trail."),
        ("ack", "NEW -> ACKNOWLEDGED."),
        ("check", "ACKNOWLEDGED -> FIELD_CHECK."),
        ("close", "FIELD_CHECK -> CLOSED with an outcome."),
    ):
        p = inc_sub.add_parser(name, help=help_text)
        p.add_argument("incident_id")
        p.add_argument("--db", type=Path, help=db_help)
        if name != "show":
            p.add_argument("--actor", default="ops", help="Who is making the change (default: ops).")
            p.add_argument("--note", default="", help="Optional note stored on the audit event.")
        if name == "close":
            p.add_argument(
                "--outcome",
                required=True,
                choices=[o.value for o in Outcome],
                help="How the field visit ended.",
            )
        p.set_defaults(func=_incidents)

    cf = sub.add_parser("config", help="Show the effective settings and their fingerprint.")
    cf.add_argument(
        "--cusum-arl0",
        action="store_true",
        help="Also print Monte-Carlo CUSUM ARL0 under N(0,1) for the fixed k/h (design check only).",
    )
    cf.set_defaults(func=_config)

    nr = sub.add_parser("nrw", help="IWA NRW / UARL / ILI planning metrics (illustrative, not NWC data).")
    nr.add_argument("--demo", action="store_true", help="Use the documented demo scenario (default).")
    nr.add_argument("--system-input", type=float, help="System input volume (m³/year).")
    nr.add_argument("--billed", type=float, default=0.0, help="Billed authorized consumption (m³/year).")
    nr.add_argument("--unbilled", type=float, default=0.0, help="Unbilled authorized consumption (m³/year).")
    nr.add_argument("--apparent", type=float, default=0.0, help="Apparent losses (m³/year).")
    nr.add_argument("--mains-km", type=float, default=50.0, help="Mains length (km).")
    nr.add_argument("--connections", type=int, default=2000, help="Number of service connections.")
    nr.add_argument("--service-km", type=float, default=20.0, help="Private service pipe length (km).")
    nr.add_argument("--pressure-m", type=float, default=40.0, help="Average pressure (m of head).")
    nr.set_defaults(func=_nrw)

    ld = sub.add_parser(
        "ldim",
        help="Run selected AquaWatch detectors through LDIM wrappers "
        "(needs prepared BattLeDIM or LeakDB data).",
    )
    ld.add_argument("--dataset", choices=["battledim", "leakdb"], default="battledim")
    ld.set_defaults(func=_ldim)

    bd = sub.add_parser("battledim", help="BattLeDIM benchmark (docs/BATTLEDIM.md).")
    bd.add_argument("step", choices=["fetch", "prepare"])
    bd.set_defaults(func=_battledim)

    lk = sub.add_parser("leakdb", help="LeakDB Hanoi demo pack (docs/LEAKDB.md).")
    lk.add_argument("step", choices=["fetch", "prepare"])
    lk.add_argument(
        "--max-scenarios",
        type=int,
        default=None,
        help="How many Hanoi scenarios to convert (default 20).",
    )
    lk.set_defaults(func=_leakdb)

    hx = sub.add_parser("halifax", help="Halifax DMA1 pack from 4TU (docs/HALIFAX.md).")
    hx.add_argument("step", choices=["fetch", "prepare"])
    hx.set_defaults(func=_halifax)
    return parser


def main(argv: list[str] | None = None) -> int:
    from aquawatch.errors import DataError
    from aquawatch.settings import SettingsError

    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except (SettingsError, DataError, FileNotFoundError) as exc:
        # Expected problems with the user's input, data or files: one clear line.
        # Anything else is a bug and keeps its full traceback.
        print(f"aquawatch {args.command}: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
