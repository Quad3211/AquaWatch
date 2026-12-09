# ruff: noqa: E501
"""One-off: embed Streamlit screenshots into the Improved pitch PPTX in Downloads."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

SRC = Path(r"C:\Users\Nathanael Coote\Downloads\AquaWatch_Jamaica_Group13_Pitch_Improved.pptx")
BACKUP = SRC.with_name(SRC.stem + "_backup_before_shots.pptx")
SHOTS = Path(__file__).resolve().parents[1] / "docs" / "screenshots" / "pitch"

TEAL = RGBColor(0x0D, 0x73, 0x77)
TEAL2 = RGBColor(0x14, 0xA3, 0xA8)
NAVY = RGBColor(0x0B, 0x25, 0x45)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MUTED = RGBColor(0xD0, 0xE8, 0xEA)
FOOTER_BAR = RGBColor(0x0B, 0x25, 0x45)

TOTAL = 9


def set_run(run, *, size_pt: float, bold: bool | None, color: RGBColor) -> None:
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = "Calibri"


def add_textbox(
    slide,
    left,
    top,
    width,
    height,
    text: str,
    *,
    size_pt: float,
    bold: bool = False,
    color: RGBColor = WHITE,
    align: PP_ALIGN = PP_ALIGN.LEFT,
):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    set_run(run, size_pt=size_pt, bold=bold, color=color)
    return box


def add_footer(slide, n: int) -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(152400), Emu(6400800), Emu(12161520), Emu(320040))
    bar.fill.solid()
    bar.fill.fore_color.rgb = FOOTER_BAR
    bar.line.fill.background()
    add_textbox(
        slide,
        Emu(365760),
        Emu(6565392),
        Emu(7315200),
        Emu(256032),
        "AQUAWATCH JA  ·  STUDENT RESEARCH PROTOTYPE",
        size_pt=10,
        color=WHITE,
    )
    add_textbox(
        slide,
        Emu(9601200),
        Emu(6565392),
        Emu(2194560),
        Emu(256032),
        f"{n:02d}  /  {TOTAL:02d}",
        size_pt=10,
        color=TEAL2,
        align=PP_ALIGN.RIGHT,
    )


def style_slide_bg(slide) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = NAVY


def add_shot_slide(
    prs: Presentation,
    *,
    section: str,
    title: str,
    left_img: Path,
    right_img: Path,
    left_cap: str,
    right_cap: str,
    page: int,
):
    # Improved deck ships a single DEFAULT layout (not blank-at-index-6).
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    style_slide_bg(slide)
    add_textbox(slide, Emu(457200), Emu(274320), Emu(11000000), Emu(274320), section, size_pt=12, color=TEAL)
    add_textbox(
        slide, Emu(457200), Emu(548640), Emu(11000000), Emu(400000), title, size_pt=22, bold=True, color=WHITE
    )

    pic_top = Emu(1100000)
    pic_w = Inches(6.0)
    left_x = Inches(0.5)
    right_x = Inches(6.85)
    if left_img.is_file():
        slide.shapes.add_picture(str(left_img), left_x, pic_top, width=pic_w)
    if right_img.is_file():
        slide.shapes.add_picture(str(right_img), right_x, pic_top, width=pic_w)

    cap_top = Emu(5200000)
    add_textbox(slide, left_x, cap_top, pic_w, Emu(350000), left_cap, size_pt=12, color=MUTED)
    add_textbox(slide, right_x, cap_top, pic_w, Emu(350000), right_cap, size_pt=12, color=MUTED)
    add_textbox(
        slide,
        Emu(457200),
        Emu(5600000),
        Emu(11000000),
        Emu(350000),
        "Screenshots from the live Streamlit app · simulated data only · investigate ≠ leak confirmed",
        size_pt=11,
        color=TEAL2,
    )
    add_footer(slide, page)
    return slide


def move_slide(prs: Presentation, old_index: int, new_index: int) -> None:
    sld_id_lst = prs.slides._sldIdLst  # noqa: SLF001
    els = list(sld_id_lst)
    el = els[old_index]
    sld_id_lst.remove(el)
    sld_id_lst.insert(new_index, el)


def renumber_text(prs: Presentation) -> None:
    renames = {
        "06  /  STACK, DEMO & HONEST LIMITS": "08  /  STACK, DEMO & HONEST LIMITS",
        "07  /  TEAM": "09  /  TEAM",
    }
    for i, slide in enumerate(prs.slides, start=1):
        for sh in slide.shapes:
            if not sh.has_text_frame:
                continue
            for para in sh.text_frame.paragraphs:
                raw = para.text
                if not raw:
                    continue
                new = raw
                for old, repl in renames.items():
                    if old in new:
                        new = new.replace(old, repl)
                if re.fullmatch(r"\d{2}\s*/\s*\d{2}", new.strip()):
                    new = f"{i:02d}  /  {TOTAL:02d}"
                if new != raw and para.runs:
                    para.runs[0].text = new
                    for run in para.runs[1:]:
                        run.text = ""


def main() -> None:
    if not SRC.is_file():
        raise SystemExit(f"missing: {SRC}")
    shutil.copy2(SRC, BACKUP)
    print(f"backup -> {BACKUP}")

    prs = Presentation(str(SRC))
    n_before = len(prs.slides)

    add_shot_slide(
        prs,
        section="06  /  APP  ·  AT A GLANCE",
        title="Streamlit dashboard — KPIs and which areas to visit first",
        left_img=SHOTS / "01-at-a-glance.jpg",
        right_img=SHOTS / "02-where-to-look-first.jpg",
        left_cap="At a glance — headline + KPIs",
        right_cap="Which areas need a visit?",
        page=6,
    )
    add_shot_slide(
        prs,
        section="07  /  APP  ·  PRETEND LEAK & SCORECARD",
        title="Live inject demo and honest AI-vs-rule comparison",
        left_img=SHOTS / "03-try-it-result.jpg",
        right_img=SHOTS / "04-how-well-it-works.jpg",
        left_cap="Try a pretend leak → Flagged for investigation",
        right_cap="How well it works — AI did not beat the simple rule here",
        page=7,
    )

    # Append order: ... old slides, shotA, shotB. Move after Results (index 4).
    move_slide(prs, n_before, 5)
    move_slide(prs, n_before + 1, 6)

    renumber_text(prs)
    prs.save(str(SRC))
    print(f"wrote {SRC}")
    print(f"slides={len(prs.slides)} (was {n_before})")


if __name__ == "__main__":
    main()
