# ruff: noqa: E501
"""Rebuild the presenter Word script (Streamlit-first) in Downloads and docs/."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_LINE_SPACING
from docx.shared import Pt, RGBColor

OUT_DOWNLOADS = Path(r"C:\Users\Nathanael Coote\Downloads\AquaWatch_Demo_Script.docx")
OUT_DOWNLOADS_V2 = Path(r"C:\Users\Nathanael Coote\Downloads\AquaWatch_Demo_Script_v2.docx")
OUT_REPO = Path(__file__).resolve().parents[1] / "docs" / "AquaWatch_Demo_Script.docx"


def _set_run(
    run, *, bold: bool = False, italic: bool = False, size: int = 11, color: RGBColor | None = None
) -> None:
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    run.font.name = "Calibri"
    if color is not None:
        run.font.color.rgb = color


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    doc.add_heading(text, level=level)


def add_para(doc: Document, text: str, *, bold: bool = False, italic: bool = False, size: int = 11) -> None:
    p = doc.add_paragraph()
    run = p.add_run(text)
    _set_run(run, bold=bold, italic=italic, size=size)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE


def add_quote(doc: Document, text: str) -> None:
    """Spoken line — slightly indented feel via italic."""
    p = doc.add_paragraph()
    run = p.add_run(text)
    _set_run(run, italic=True, size=11, color=RGBColor(0x1A, 0x1A, 0x1A))
    p.paragraph_format.left_indent = Pt(12)
    p.paragraph_format.space_after = Pt(8)


def add_bullets(doc: Document, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(item, style="List Bullet")
        for run in p.runs:
            _set_run(run, size=11)


def build() -> Document:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    add_heading(doc, "AquaWatch Jamaica — Presenter Script & Briefing Pack", 1)
    add_para(
        doc, "Group 13 · Smart Caribbean Utilities · Research prototype (simulated data only)", italic=True
    )
    add_para(
        doc,
        "Presenter: Mahatma Williams · Backup: Nathanael Coote\n"
        "Primary surface: the Streamlit app (not the PowerPoint). Keep the deck closed unless the app fails.\n"
        "App prep (once on the laptop): aquawatch demo prepare → aquawatch demo check → "
        "python -m streamlit run app.py\n"
        "Sidebar: Data = Simulated network · Method = Flow + pressure rule (default). "
        "Wait until it says using saved/precomputed scores — not “Training live”.\n"
        "Target time: about 3½–4 minutes, all on Streamlit.",
    )

    add_heading(doc, "Part A — What to say (Streamlit walkthrough)", 1)
    add_para(
        doc,
        "Present from the live app. Do not narrate PowerPoint slides. "
        "AquaWatch is a student research prototype on simulated zone meters. "
        "An alert means “investigate this pattern”, not “a leak is confirmed”. "
        "It is not endorsed by NWC or any utility.",
        italic=True,
    )
    add_para(
        doc,
        "Click path: At a glance → (optional Investigation brief / Warnings) → "
        "Try a pretend leak → Add the leak and check → How well it works → close.",
        italic=True,
    )

    add_heading(doc, "1. Open — At a glance visible (~20 sec)", 2)
    add_para(doc, "Browser on Streamlit. Point at the simulated-data banner.", italic=True)
    add_quote(
        doc,
        "We’re Group 13. AquaWatch Jamaica is a student research prototype. "
        "You’re looking at the live app — not slides. "
        "It reads hourly flow and pressure for metered areas of a water network — what utilities "
        "call zones or DMAs — and flags hours that look unusual compared with that area’s own "
        "normal pattern, so a crew knows where to check first. "
        "Everything we show today uses simulated data, not live NWC telemetry. "
        "An alert means investigate — not that a leak is confirmed. Not endorsed by NWC.",
    )

    add_heading(doc, "2. At a glance — problem + what you see (~45 sec)", 2)
    add_quote(
        doc,
        "Jamaica’s National Water Commission reports very high non-revenue water — the regulator’s "
        "FY 2024/25 figure is about seventy-four percent of production. That figure is not "
        "“leaks only”; it also includes theft, meter issues, and unbilled use. "
        "Field teams already use district metered areas, loggers, and acoustic surveys. "
        "Our research question is narrower: can software turn zone-level readings into a short, "
        "ranked list of unusual patterns worth investigating first — without pretending to "
        "replace the people who confirm and repair leaks?",
    )
    add_quote(
        doc,
        "At a glance answers that for one window: one sentence summary of the period, how many "
        "warnings, estimated extra water, and traffic-light cards for which areas to visit first — "
        "go first, check soon, or looks normal. "
        "Optional: open the Investigation brief — visit order plus why the top warnings were "
        "reported. Still investigate, not confirmed.",
    )

    add_heading(doc, "3. What AquaWatch does — while still on the app (~40 sec)", 2)
    add_quote(
        doc,
        "Behind this screen AquaWatch works in three layers. First, it learns what “normal” looks "
        "like for each zone: typical inflow and pressure for every hour, separately for weekdays "
        "and weekends, from the earlier part of the dataset. That step uses statistics only — "
        "medians — and never uses leak labels. Second, it scores every new hour with both simple "
        "engineering rules and a machine-learning model called an Isolation Forest. The rules ask "
        "clear questions like “is flow clearly up and pressure down together?” The Isolation Forest "
        "asks how unusual this combination of deviations is compared with what it has seen. "
        "Unusual hours become warnings with a plain-language reason and an estimate of extra water. "
        "Third, the app ranks areas to visit, lets us inject a pretend leak live, and optionally "
        "uses a Grok chat with local document search to explain what’s on screen. That chat does "
        "not detect leaks — only the local detectors do.",
    )
    add_para(doc, "Optional click: Warnings tab — one reason line, then return.", italic=True)
    add_para(doc, "Honest line you can repeat:", bold=True)
    add_quote(
        doc,
        "On our main simulated test, the Isolation Forest alone did not beat the simple "
        "flow-and-pressure rule. So the app’s default detector is still that rule. AI sits beside "
        "the rules for comparison, in a vote ensemble, and in the optional explain chat — it is "
        "not magically better than a good rule on this data.",
    )

    add_heading(doc, "4. Evidence — one breath (~15 sec)", 2)
    add_quote(
        doc,
        "We don’t hang the story on a tiny fourteen-day hand-made CSV. The main evidence is a "
        "hundred-and-twenty-day hydraulic simulation: five zones, forty injected leaks, twenty-one "
        "scored in a held-out window after a chronological train/test split. Leak labels are used "
        "only to score results — tests enforce that they never train the model. We also stress "
        "intermittent supply lock-offs, walk-forward folds, and public packs like BattLeDIM, "
        "LeakDB, and an unlabelled Halifax DMA check — with our own detectors, not as official "
        "competition leaderboard scores.",
    )

    add_heading(doc, "5. Live click — Try a pretend leak (~40 sec)", 2)
    add_para(doc, "Click the Try a pretend leak tab.", italic=True)
    add_quote(
        doc,
        "Try a pretend leak. I’ll leave the defaults — about ten percent extra flow, twenty-four "
        "hours, pressure down. Click Add the leak and check. After: flagged for investigation — "
        "with a plain reason and estimated extra water. That’s the live moment: a new pattern goes "
        "in, a warning comes out. The underlying detectors are the same local methods — not the chat.",
    )

    add_heading(doc, "6. How well it works — honest numbers (~30 sec)", 2)
    add_para(doc, "Click the How well it works tab.", italic=True)
    add_quote(
        doc,
        "How well it works. On that held-out window, event-level: the default flow-plus-pressure "
        "rule caught nineteen of twenty-one leaks at about point-four false alarms per zone-week. "
        "The Isolation Forest caught eighteen of twenty-one but with more false alarms — about "
        "point-nine per zone-week. A vote of AI plus three rules caught all twenty-one. "
        "Random alarms with the same budget as the AI also “caught” eighteen — so we never quote "
        "catch rate alone. Honest takeaway: on this simulation the simple rule beats AI alone; "
        "the vote is strongest; the app default stays the rule.",
    )

    add_heading(doc, "7. Close (~10 sec)", 2)
    add_quote(
        doc,
        "AquaWatch flags unusual patterns for investigation. It does not confirm a leak, find the "
        "pipe, or prove real water savings. Thank you — questions welcome.",
    )

    add_heading(doc, "Ultra-short backup (under 2 minutes, still on Streamlit)", 2)
    add_para(
        doc,
        "Open banner one line → pretend leak click → How well it works one line "
        "(rule 19/21, AI 18/21, vote 21/21, random caveat) → “investigate, not confirmed.” "
        "Do not open the PowerPoint unless Streamlit fails.",
    )

    add_heading(doc, "Pitch-safe lines (memorise)", 2)
    add_para(doc, "Can say", bold=True)
    add_bullets(
        doc,
        [
            "Flags unusual zone flow/pressure patterns for investigation.",
            "On this named simulated run: quote event-level catch counts and false alarms per zone-week.",
            "Complements logger data and field checks; does not replace acoustic surveys.",
            "Training never uses leak labels; supply cuts/refills are masked so refill surges are not treated as leaks.",
            "Ask AquaWatch / Explain buttons only rewrite explanations — they do not detect leaks.",
        ],
    )
    add_para(doc, "Cannot say", bold=True)
    add_bullets(
        doc,
        [
            "Confirms a leak, or finds which pipe.",
            "Saves a specific volume of real NWC water.",
            "Outperforms NWC or Miya in the field.",
            "Isolation Forest is always better than a simple rule (on our WNTR data it is not, on false-alarm burden).",
            "Official BattLeDIM / LeakDB competition leaderboard scores.",
            "Endorsed by NWC or any named organisation.",
        ],
    )

    # ─── Part B: briefing ─────────────────────────────────────────────
    add_heading(doc, "Part B — Briefing notes (after the script)", 1)
    add_para(
        doc,
        "Use this section for Q&A, judges who dig deeper, or your own prep. "
        "All performance numbers below are on simulated or public-benchmark data unless stated.",
        italic=True,
    )

    add_heading(doc, "1. Streamlit map (what each tab is for)", 2)
    add_bullets(
        doc,
        [
            "At a glance — headline, visit-first cards, optional Investigation brief (demo home).",
            "Ask AquaWatch — optional Grok + local docs chat; never detects leaks.",
            "Try a pretend leak — live inject into a held-out copy (main wow click).",
            "Warnings — ranked incidents with plain reasons and crew briefs.",
            "One area over time — measured vs expected flow/pressure for one zone.",
            "How well it works — honest scorecard for the loaded window.",
            "How big should areas be? — DMA sizing study (skip unless asked).",
        ],
    )

    add_heading(doc, "2. Detection methods — what each one does and its rules", 2)

    add_para(doc, "Shared idea first", bold=True)
    add_para(
        doc,
        "Every method compares each zone-hour to an expected “normal” profile: median flow "
        "(and pressure where used) for that zone × weekday/weekend × hour of day, learned from "
        "the training window only. Chronological split — no future data in training. "
        "Leak labels are never training features.",
    )

    add_para(doc, "Simple flow rule", bold=True)
    add_bullets(
        doc,
        [
            "What it does: flags hours when inflow is clearly above expected.",
            "Rule: flow more than 25% above expected (threshold 0.25 in configs/default.toml).",
            "Strength: very few false alarms on the continuous sim; misses many small leaks (about 10/21).",
            "Use: simplest baseline; not the app default.",
        ],
    )

    add_para(doc, "Flow + pressure rule (app default)", bold=True)
    add_bullets(
        doc,
        [
            "What it does: looks for the classic leak signature — more water in and pressure down together.",
            "Rule: flow at least 2.5 robust standard deviations high AND pressure at least 1.0 robust SD low, at the same hour.",
            "Strength: best balance on the main 120-day sim (19/21 leaks, ~0.4 false alarms per zone-week).",
            "Use: default in the Streamlit sidebar.",
        ],
    )

    add_para(doc, "Night flow (MNF)", bold=True)
    add_bullets(
        doc,
        [
            "What it does: industry-style minimum night flow check when legitimate use is lowest.",
            "Rule: night window 02:00–04:00; compare to a lagged median of earlier nights "
            "(14-night lookback, 7-night lag so a new leak cannot enter its own baseline); "
            "flag if ≥ 3 MAD above baseline and at least 5% higher.",
            "Strength: catches every leak on continuous supply in our sim; weak where nights are lock-offs.",
            "Use: classic utility check; do not rely on it alone in intermittent zones.",
        ],
    )

    add_para(doc, "CUSUM on flow", bold=True)
    add_bullets(
        doc,
        [
            "What it does: accumulates small, steady excesses over time instead of judging each hour alone.",
            "Rule: allowance k = 0.5 robust SD/hour; alarm level h = 8; can hold the statistic across supply-masked hours.",
            "Strength: strong on continuous supply and in walk-forward tests; alarms can run on after a repair.",
            "Use: good when crews want sensitivity to small persistent leaks.",
        ],
    )

    add_para(doc, "Isolation Forest (the main ML / “AI detector”)", bold=True)
    add_bullets(
        doc,
        [
            "What it does: unsupervised anomaly detection on flow deviation and pressure deviation. "
            "It builds many random trees that try to isolate each reading; unusual points are isolated faster and score higher.",
            "Settings: 300 trees, contamination ≈ 1% of hours; training drops extreme rows with robust z > 3.5 (still no leak labels).",
            "Strength: pattern-spotting without hand-written thresholds; on our sim it did not beat the flow+pressure rule on false alarms.",
            "Variants: + persistence (also sees 6 h / 24 h mean flow deviation); + neighbours (mean other-zone flow deviation — experimental).",
            "Use: compared beside rules; included in the vote; not the default alone.",
        ],
    )

    add_para(doc, "Vote (k of 4)", bold=True)
    add_bullets(
        doc,
        [
            "What it does: ensemble — alarms when at least 2 of (flow+pressure, night flow, CUSUM, Isolation Forest) "
            "have alarmed for that zone within 24 hours, and at least one is alarming now.",
            "Strength: most consistent across continuous and intermittent tests in our work (e.g. 21/21 on the main split).",
            "Use: hourly scoring job default in config; selectable in the app.",
        ],
    )

    add_heading(doc, "3. Where the data comes from — and how simulation works", 2)
    add_para(doc, "Important honesty point", bold=True)
    add_para(
        doc,
        "We do not use real NWC customer or SCADA feeds. There is no live utility connection. "
        "“Historical data” in AquaWatch means the earlier chronological slice of our simulated "
        "(or public benchmark) time series used to learn each zone’s normal pattern — not a "
        "download of Jamaica’s operational archive.",
    )

    add_para(doc, "Main dataset (what you demo)", bold=True)
    add_bullets(
        doc,
        [
            "Built with WNTR (US EPA / Sandia hydraulic toolkit) in src/aquawatch/simulate.py.",
            "Network: one reservoir feeding a trunk main; five branching zones (each a small pipe grid) with inlet flow meters and far-end pressure.",
            "Demand: residential daily profile (morning/evening peaks); weekends slightly different; per-node noise.",
            "Leaks: 40 pressure-dependent orifice leaks over 120 days (abrupt bursts and slowly growing leaks), sizes from a few percent to large fractions of zone inflow.",
            "Meters: inlet flow in m³/h (±1% noise); pressure in metres (±0.15 m noise).",
            "Train/test: cutoff 2026-07-31 → ~60 days to learn normal, ~60 days held out (21 scored test leaks).",
            "Optional intermittent scenario: lock-offs in zones 04–05 with refill surges (rooftop-tank style) — common in Jamaica; supply hours are masked so refills are not called leaks.",
        ],
    )

    add_para(doc, "Other data packs", bold=True)
    add_bullets(
        doc,
        [
            "Original 14-day demo CSV: hand-designed synthetic rows for an early pitch — too few test leaks to separate methods; keep as a small starter, not the main evidence.",
            "BattLeDIM / LeakDB: public research benchmarks (after explicit fetch). We run AquaWatch’s own detectors on prepared files — not the official ASCE or MATLAB scorers.",
            "Halifax DMA1 (4TU): real hourly flow/pressure with no leak labels — alarm-density check only; not NWC data.",
        ],
    )

    add_heading(doc, "4. How the AI works (detectors vs chat)", 2)
    add_para(doc, "Detection AI (Isolation Forest)", bold=True)
    add_bullets(
        doc,
        [
            "Learns from unlabelled training hours only (plus a robust filter to drop already-extreme rows).",
            "Features: how far flow and pressure sit from that zone’s expected hour profile.",
            "Output: anomaly scores → alarms → merged incidents with reasons.",
            "Saved safely with skops (not pickle) under models/ for the demo.",
        ],
    )
    add_para(doc, "Explain / Ask AquaWatch AI (Grok + local RAG)", bold=True)
    add_bullets(
        doc,
        [
            "Optional. Needs an API key. Button-only or chat-tab — never auto-detects leaks.",
            "Retrieves allowlisted project docs (model card, datasheets, README, etc.) and combines them with what’s on screen.",
            "Must not invent metrics. Numbers come from the scorecard / docs / on-screen context.",
            "Safe actions only (lint, tests, evaluate, settings) — cannot edit files or talk to SCADA.",
        ],
    )

    add_heading(doc, "5. Where “historical / normal” comes from in the app", 2)
    add_bullets(
        doc,
        [
            "For Simulated network: the first ~60 days of the WNTR run (before the cutoff) are the history used to learn normals.",
            "Expected flow/pressure = median by zone × day type × hour (or rolling 28-day profile if selected).",
            "Supply-off hours and the first refill hours after supply returns are left out of training and never raise leak alarms.",
            "Flat-lined / zero / no-baseline meters are treated as sensor problems, not leaks.",
            "If you upload a CSV, you pick the training cutoff — same idea: past = history, future = score window.",
        ],
    )

    add_heading(doc, "6. Limitations (say these before someone else does)", 2)
    add_bullets(
        doc,
        [
            "Simulated and public-benchmark data only — not proven on NWC field telemetry.",
            "Alert ≠ confirmed leak; no pipe localisation inside a zone.",
            "Does not estimate real water saved or control pumps/valves (read-only analytics).",
            "Small leaks in large zones are hard (DMA sizing study; BattLeDIM often near random).",
            "Isolation Forest alone did not beat the flow+pressure rule on our main sim false-alarm burden.",
            "Night flow fails when nights are lock-offs; refill surges look like bursts if supply masking is off.",
            "Simulation is cleaner than reality: no holidays, theft, meter drift, or messy ops — treat scores as an upper bound until a shadow-mode pilot on approved data.",
            "Chat LLM can be wrong; answers must stay grounded in docs and on-screen facts.",
        ],
    )

    add_heading(doc, "Stage checklist", 2)
    add_bullets(
        doc,
        [
            "aquawatch demo prepare → aquawatch demo check → Streamlit",
            "Sidebar: Simulated network · Flow + pressure rule",
            "Warm Try a pretend leak once before you present",
            "Tabs: At a glance → Try a pretend leak → How well it works",
            "Keep the PowerPoint closed unless Streamlit fails",
            "If app fails: docs/screenshots/ + this script’s numbers (optional pre-recorded video)",
        ],
    )

    add_para(
        doc,
        "Sources for deeper reading in the repo: docs/MODEL_CARD.md, data/simulated/DATASHEET.md, "
        "docs/AI_IN_AQUAWATCH.md, docs/APP_UI.md, docs/INDUSTRY.md, docs/DEMO_SCRIPT.md, configs/default.toml.",
        italic=True,
    )
    return doc


def _save(doc: Document, path: Path) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(path))
        print(f"wrote {path}")
        return True
    except PermissionError:
        print(f"locked (skipped): {path}")
        return False


def main() -> None:
    doc = build()
    # Prefer the v2 path the presenter is using; also refresh the unversioned Downloads copy.
    wrote_v2 = _save(doc, OUT_DOWNLOADS_V2)
    wrote_main = _save(doc, OUT_DOWNLOADS)
    if not wrote_v2 and not wrote_main:
        alt = OUT_DOWNLOADS_V2.with_name("AquaWatch_Demo_Script_v3.docx")
        if not _save(doc, alt):
            raise SystemExit("Could not write any Downloads copy — close Word and re-run.")
    _save(doc, OUT_REPO)


if __name__ == "__main__":
    main()
