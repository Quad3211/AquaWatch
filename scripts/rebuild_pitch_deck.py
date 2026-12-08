# ruff: noqa: E501
"""Rebuild docs/pitch/AquaWatch_Jamaica_Group13_Pitch.pptx from current project facts.

Run: python scripts/rebuild_pitch_deck.py
Requires python-pptx (already available in the environment used for this deck).
Does not add a project dependency — uses whatever python-pptx is on the runner.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "pitch" / "AquaWatch_Jamaica_Group13_Pitch.pptx"
ZIP_OUT = ROOT / "docs" / "pitch" / "AquaWatch_Group13_Pitch_Pack.zip"
SHOTS = ROOT / "docs" / "screenshots" / "pitch"
TOTAL_SLIDES = 9

NAVY = RGBColor(0x0A, 0x12, 0x20)
CARD = RGBColor(0x11, 0x1B, 0x2E)
BLUE = RGBColor(0x3B, 0x82, 0xF6)
CYAN = RGBColor(0x22, 0xD3, 0xEE)
WHITE = RGBColor(0xE6, 0xED, 0xF7)
MUTED = RGBColor(0x8F, 0xA3, 0xBF)
AMBER = RGBColor(0xFB, 0xBF, 0x24)
BORDER = RGBColor(0x1F, 0x2C, 0x44)


def add_bg(slide, prs: Presentation, color: RGBColor = NAVY) -> None:
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    sp_tree = slide.shapes._spTree
    sp = shape._element
    sp_tree.remove(sp)
    sp_tree.insert(2, sp)


def set_run(run, *, size: int = 18, bold: bool = False, color: RGBColor = WHITE) -> None:
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = "Calibri"


def add_text(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    lines: list[str],
    *,
    size: int = 18,
    bold: bool = False,
    color: RGBColor = WHITE,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        run = p.add_run()
        run.text = line
        set_run(run, size=size, bold=bold, color=color)


def add_paras(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    paragraphs: list[tuple[str, int, bool, RGBColor]],
) -> None:
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    for i, (text, size, bold, color) in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(6)
        run = p.add_run()
        run.text = text
        set_run(run, size=size, bold=bold, color=color)


def footer(slide, n: int, total: int = TOTAL_SLIDES) -> None:
    add_text(
        slide,
        0.5,
        7.05,
        8,
        0.3,
        ["AQUAWATCH JA  /  STUDENT RESEARCH PROTOTYPE"],
        size=10,
        color=MUTED,
    )
    add_text(
        slide,
        11.5,
        7.05,
        1.5,
        0.3,
        [f"{n:02d}  /  {total:02d}"],
        size=10,
        color=MUTED,
        align=PP_ALIGN.RIGHT,
    )


def card(slide, left: float, top: float, width: float, height: float) -> None:
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = CARD
    shape.line.color.rgb = BORDER
    shape.adjustments[0] = 0.1


def add_shot(slide, path: Path, left: float, top: float, width: float) -> bool:
    """Embed a Streamlit screenshot if the file exists. Returns True when placed."""
    if not path.is_file():
        return False
    slide.shapes.add_picture(str(path), Inches(left), Inches(top), width=Inches(width))
    return True


def build() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # 1 title
    s = prs.slides.add_slide(blank)
    add_bg(s, prs)
    add_text(s, 0.7, 1.4, 12, 0.4, ["SMART CARIBBEAN UTILITIES  /  GROUP 13"], size=14, color=CYAN, bold=True)
    add_text(s, 0.7, 2.0, 12, 1.0, ["AquaWatch Jamaica"], size=44, bold=True)
    add_text(
        s,
        0.7,
        3.1,
        11,
        0.8,
        [
            "Research prototype that flags unusual zone flow and pressure patterns",
            "so a crew knows where to investigate first — simulated data only.",
        ],
        size=20,
        color=MUTED,
    )
    add_text(
        s,
        0.7,
        4.4,
        10,
        0.4,
        ["Updated pitch pack  ·  December 2026  ·  Aligned to live demo script"],
        size=14,
        color=BLUE,
        bold=True,
    )
    add_text(
        s,
        0.7,
        5.2,
        11,
        0.6,
        [
            "Not endorsed by NWC or any utility. An alert means investigate, not leak confirmed.",
            "Say-this script: docs/DEMO_SCRIPT.md",
        ],
        size=14,
        color=AMBER,
    )
    footer(s, 1)

    # 2 problem
    s = prs.slides.add_slide(blank)
    add_bg(s, prs)
    add_text(s, 0.5, 0.35, 12, 0.4, ["02  /  PROBLEM & USER"], size=14, color=CYAN, bold=True)
    add_text(s, 0.5, 0.75, 12, 0.5, ["A persistent Jamaican water-loss challenge"], size=28, bold=True)
    card(s, 0.5, 1.5, 4.0, 2.2)
    add_text(s, 0.7, 1.65, 3.6, 0.3, ["LATEST REGULATOR FIGURE"], size=11, color=MUTED, bold=True)
    add_text(s, 0.7, 2.0, 3.6, 0.7, ["74.19%"], size=40, bold=True, color=CYAN)
    add_text(
        s,
        0.7,
        2.8,
        3.6,
        0.7,
        ["NWC non-revenue water (FY 2024/25)", "243.9 million m³ reported NRW volume"],
        size=13,
        color=MUTED,
    )
    add_paras(
        s,
        5.0,
        1.5,
        7.5,
        3.5,
        [
            (
                "Proposed user: a utility leakage-control team deciding which zones to check first.",
                16,
                False,
                WHITE,
            ),
            (
                "NRW includes physical losses, theft, meter issues, and unbilled use — not “leaks only.”",
                15,
                False,
                MUTED,
            ),
            (
                "Local programmes already use DMAs, flow/pressure loggers, modelling, and field repairs (NWC / Miya).",
                15,
                False,
                MUTED,
            ),
            (
                "Hypothesis: can software turn zone readings into a short, ranked list of unusual patterns for investigation?",
                16,
                True,
                WHITE,
            ),
        ],
    )
    add_text(
        s,
        0.5,
        5.5,
        12,
        0.8,
        [
            "Sources (from earlier research): OUR Annual Report 2024/25; NWC NRW programme materials.",
            "AquaWatch does not claim to replace acoustic surveys or confirm field leaks.",
        ],
        size=12,
        color=MUTED,
    )
    footer(s, 2)

    # 3 product now
    s = prs.slides.add_slide(blank)
    add_bg(s, prs)
    add_text(s, 0.5, 0.3, 12, 0.35, ["03  /  WHAT THE PRODUCT DOES NOW"], size=14, color=CYAN, bold=True)
    add_text(s, 0.5, 0.7, 12, 0.45, ["From zone readings to ranked investigation leads"], size=26, bold=True)
    steps = [
        ("1. Learn normal", "Zone × weekday/weekend × hour expected flow & pressure — label-free"),
        ("2. Score hours", "Rules + Isolation Forest + vote; masks supply cuts & dead sensors"),
        ("3. Rank warnings", "Extra water, plain reason, investigation brief (visit order)"),
        ("4. Explain", "Dashboard + Ask AquaWatch; Grok rewrites only on button (no detection)"),
    ]
    for i, (title, body) in enumerate(steps):
        x = 0.5 + i * 3.15
        card(s, x, 1.4, 3.0, 2.0)
        add_text(s, x + 0.15, 1.55, 2.7, 0.4, [title], size=16, bold=True, color=CYAN)
        add_text(s, x + 0.15, 2.1, 2.7, 1.1, [body], size=13, color=WHITE)
    add_paras(
        s,
        0.5,
        3.7,
        12,
        2.8,
        [
            ("Built in the Streamlit app today", 16, True, WHITE),
            (
                "• At a glance (incl. investigation brief) · Warnings · Charts · How well it works · DMA sizing",
                14,
                False,
                MUTED,
            ),
            (
                "• Try a pretend leak · Ask AquaWatch · Explain / crew note / brief with AI (button-only)",
                14,
                False,
                MUTED,
            ),
            (
                "• Default detector: flow + pressure rule. Also: night flow, CUSUM, Isolation Forest (+ variants), vote",
                14,
                False,
                MUTED,
            ),
            (
                "• CLI: evaluate · walk-forward · ablation · intermittent · BattLeDIM · LeakDB · NRW/ILI · incidents",
                14,
                False,
                MUTED,
            ),
            (
                "Honest limit: flags unusual readings for investigation. Does not confirm leaks, locate pipes, or claim water saved.",
                14,
                True,
                AMBER,
            ),
        ],
    )
    footer(s, 3)

    # 4 evidence
    s = prs.slides.add_slide(blank)
    add_bg(s, prs)
    add_text(s, 0.5, 0.3, 12, 0.35, ["04  /  EVIDENCE BASE"], size=14, color=CYAN, bold=True)
    add_text(
        s,
        0.5,
        0.7,
        12,
        0.45,
        ["Hydraulic simulation — not the old 14-day demo alone"],
        size=26,
        bold=True,
    )
    stats = [
        ("120 days", "WNTR network"),
        ("5 zones", "inlet flow + pressure"),
        ("40 leaks", "abrupt + growing"),
        ("21 scored", "held-out window"),
    ]
    for i, (big, small) in enumerate(stats):
        x = 0.5 + i * 3.15
        card(s, x, 1.35, 3.0, 1.5)
        add_text(s, x + 0.15, 1.5, 2.7, 0.55, [big], size=28, bold=True, color=CYAN)
        add_text(s, x + 0.15, 2.2, 2.7, 0.4, [small], size=13, color=MUTED)
    add_paras(
        s,
        0.5,
        3.2,
        12,
        3.2,
        [
            (
                "Train / test: cutoff 2026-07-31 → 60 days train, 60 days held out. Labels never used for training (enforced by tests).",
                15,
                False,
                WHITE,
            ),
            (
                "Also tested: intermittent lock-offs; walk-forward; DMA sizing; BattLeDIM + LeakDB (our detectors only — not official leaderboards).",
                15,
                False,
                MUTED,
            ),
            (
                "Original 14-day demo CSV remains for a quick path, but is too small to separate methods (only ~3 test leaks).",
                15,
                False,
                MUTED,
            ),
            (
                "Do not quote the early pitch’s point-wise 91.7% precision / 75.9% recall — those used labels in training and are obsolete.",
                15,
                True,
                AMBER,
            ),
        ],
    )
    footer(s, 4)

    # 5 results
    s = prs.slides.add_slide(blank)
    add_bg(s, prs)
    add_text(
        s,
        0.5,
        0.25,
        12,
        0.3,
        ["05  /  RESULTS  ·  EVENT-LEVEL  ·  SIMULATED ONLY"],
        size=14,
        color=CYAN,
        bold=True,
    )
    add_text(s, 0.5, 0.6, 12, 0.4, ["Held-out WNTR window (21 test leaks)"], size=26, bold=True)
    rows = [
        ("Method", "Leaks caught", "False / zone-week", "Median hours"),
        ("Flow + pressure rule (default)", "19 of 21", "0.4", "5 h"),
        ("Isolation Forest (AI)", "18 of 21", "0.9", "6 h"),
        ("Vote (k of 4)", "21 of 21", "0.5", "4 h"),
        ("Random (same AI alarm budget)", "18 of 21", "2.9", "8 h"),
    ]
    for r, row in enumerate(rows):
        y = 1.2 + r * 0.55
        for c, cell in enumerate(row):
            x = 0.5 + c * 3.15
            if r == 0:
                add_text(s, x, y, 3.0, 0.4, [cell], size=12, bold=True, color=MUTED)
            else:
                add_text(
                    s,
                    x,
                    y,
                    3.0,
                    0.4,
                    [cell],
                    size=15,
                    bold=(c == 0),
                    color=CYAN if c == 0 else WHITE,
                )
    add_paras(
        s,
        0.5,
        4.2,
        12,
        2.4,
        [
            (
                "How to read this: event-level scores with 95% CIs — not point-wise hour precision/recall.",
                15,
                False,
                WHITE,
            ),
            (
                "Honest takeaway: on this simulation the simple flow+pressure rule beats Isolation Forest alone; the vote (AI + rules) is strongest.",
                15,
                True,
                WHITE,
            ),
            (
                "App default is the flow+pressure rule. AI must earn its place against rules and a random baseline.",
                15,
                False,
                MUTED,
            ),
            (
                "Self-score for “how much AI?” in docs/AI_IN_AQUAWATCH.md: 6 / 10 — central to detection & chat, not better than rules by itself here.",
                14,
                False,
                MUTED,
            ),
        ],
    )
    footer(s, 5)

    # 6 app screenshots — At a glance + visit-first (demo path steps 1)
    s = prs.slides.add_slide(blank)
    add_bg(s, prs)
    add_text(s, 0.5, 0.25, 12, 0.3, ["06  /  APP  ·  AT A GLANCE"], size=14, color=CYAN, bold=True)
    add_text(
        s,
        0.5,
        0.55,
        12,
        0.35,
        ["Streamlit dashboard — simulated data banner, KPIs, which areas to visit first"],
        size=18,
        bold=True,
    )
    placed = [
        add_shot(s, SHOTS / "01-at-a-glance.jpg", 0.45, 1.1, 6.1),
        add_shot(s, SHOTS / "02-where-to-look-first.jpg", 6.75, 1.1, 6.1),
    ]
    add_text(s, 0.5, 5.55, 6.0, 0.35, ["At a glance — headline + KPIs"], size=13, color=MUTED)
    add_text(s, 6.8, 5.55, 6.0, 0.35, ["Which areas need a visit?"], size=13, color=MUTED)
    if not all(placed):
        add_text(
            s,
            0.5,
            6.0,
            12,
            0.4,
            ["Missing files under docs/screenshots/pitch/ — re-copy from docs/screenshots/."],
            size=12,
            color=AMBER,
        )
    else:
        add_text(
            s,
            0.5,
            6.0,
            12,
            0.4,
            ["Screenshots from the live Streamlit app (research prototype · simulated utility data)."],
            size=12,
            color=MUTED,
        )
    footer(s, 6)

    # 7 app screenshots — pretend leak + how well it works (demo path steps 2–3)
    s = prs.slides.add_slide(blank)
    add_bg(s, prs)
    add_text(
        s, 0.5, 0.25, 12, 0.3, ["07  /  APP  ·  PRETEND LEAK & SCORECARD"], size=14, color=CYAN, bold=True
    )
    add_text(
        s,
        0.5,
        0.55,
        12,
        0.35,
        ["Live inject demo and honest AI-vs-rule comparison"],
        size=18,
        bold=True,
    )
    add_shot(s, SHOTS / "03-try-it-result.jpg", 0.45, 1.1, 6.1)
    add_shot(s, SHOTS / "04-how-well-it-works.jpg", 6.75, 1.1, 6.1)
    add_text(
        s,
        0.5,
        5.55,
        6.0,
        0.35,
        ["Try a pretend leak → Flagged for investigation"],
        size=13,
        color=MUTED,
    )
    add_text(
        s,
        6.8,
        5.55,
        6.0,
        0.35,
        ["How well it works — AI did not beat the simple rule here"],
        size=13,
        color=MUTED,
    )
    add_text(
        s,
        0.5,
        6.0,
        12,
        0.4,
        ["Say-this path: docs/DEMO_SCRIPT.md  ·  Prep: aquawatch demo prepare && aquawatch demo check"],
        size=12,
        color=MUTED,
    )
    footer(s, 7)

    # 8 demo / limits
    s = prs.slides.add_slide(blank)
    add_bg(s, prs)
    add_text(s, 0.5, 0.3, 12, 0.35, ["08  /  STACK, DEMO & HONEST LIMITS"], size=14, color=CYAN, bold=True)
    add_text(s, 0.5, 0.7, 12, 0.4, ["What judges will see and what we will not claim"], size=24, bold=True)
    card(s, 0.5, 1.3, 6.0, 4.4)
    add_paras(
        s,
        0.7,
        1.45,
        5.6,
        4.1,
        [
            ("Stack", 16, True, CYAN),
            (
                "Python · Pandas · scikit-learn · Streamlit · Plotly · WNTR simulator · SQLite ops store",
                14,
                False,
                WHITE,
            ),
            ("Live demo path (say docs/DEMO_SCRIPT.md)", 16, True, CYAN),
            ("1. At a glance — summary + visit-first cards (+ investigation brief)", 14, False, WHITE),
            ("2. Try a pretend leak — defaults → “Flagged for investigation”", 14, False, WHITE),
            ("3. How well it works — AI did not beat the simple rule here", 14, False, WHITE),
            ("Prep: aquawatch demo prepare && aquawatch demo check", 13, False, MUTED),
            ("Sidebar: Simulated network · Flow + pressure rule", 13, False, MUTED),
        ],
    )
    card(s, 6.8, 1.3, 5.9, 4.4)
    add_paras(
        s,
        7.0,
        1.45,
        5.5,
        4.1,
        [
            ("We will not claim", 16, True, AMBER),
            ("• Real NWC accuracy, water savings, or endorsement", 14, False, WHITE),
            ("• That an alert is a confirmed leak or finds the pipe", 14, False, WHITE),
            ("• That Isolation Forest alone is best on this data", 14, False, WHITE),
            ("• Obsolete Nov point-wise precision/recall figures", 14, False, WHITE),
            ("• Official BattLeDIM / LeakDB competition scores", 14, False, WHITE),
            ("Biggest risk", 16, True, CYAN),
            (
                "No real utility telemetry yet — simulation / public-benchmark only.",
                14,
                False,
                WHITE,
            ),
        ],
    )
    footer(s, 8)

    # 9 team
    s = prs.slides.add_slide(blank)
    add_bg(s, prs)
    add_text(s, 0.5, 0.3, 12, 0.35, ["09  /  TEAM"], size=14, color=CYAN, bold=True)
    add_text(s, 0.5, 0.7, 12, 0.4, ["Group 13 roles"], size=26, bold=True)
    roles = [
        ("Team Lead", "Nathanael Coote", "Research, deadlines, honesty rules, trainer updates"),
        ("Data & Model", "Nickel Small · Nicholas Smalling", "Sim data, detectors, metrics, evaluation"),
        ("Interface", "Jason Williams · Romaro Dixion", "Streamlit dashboard, charts, alerts, demo UX"),
        ("Tester & Presenter", "Mahatma Williams", "Scenarios, README, slides, live demo"),
    ]
    for i, (role, names, work) in enumerate(roles):
        y = 1.35 + i * 1.15
        card(s, 0.5, y, 12.3, 1.05)
        add_text(s, 0.7, y + 0.15, 3.5, 0.35, [role], size=14, bold=True, color=CYAN)
        add_text(s, 4.3, y + 0.15, 8.2, 0.35, [names], size=16, bold=True, color=WHITE)
        add_text(s, 0.7, y + 0.55, 11.8, 0.35, [work], size=13, color=MUTED)
    footer(s, 9)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    with zipfile.ZipFile(ZIP_OUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(OUT, OUT.name)
    print(f"Wrote {OUT}")
    print(f"Wrote {ZIP_OUT}")
    print(f"slides={len(prs.slides)}")


if __name__ == "__main__":
    build()
