"""Build report/presentation/charging_under_uncertainty_video.pptx: the slides the video needs, in video order.

Starts from the v1 deck (report/presentation/charging_under_uncertainty.pptx) so the style is identical,
keeps and reorders the slides that video_script.md uses, swaps the perfect-information bar chart for the
one-dot-per-weekday figure, tags the slides that back up each artifact demo segment, links the artifact
on the title slide and ends with a thank-you slide. The monthly-cap slide is not used in the video.
The v1 deck itself is not modified.

Run from the repo root:  python report/build_video_deck.py
"""

from __future__ import annotations

import copy
import re
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "report" / "presentation" / "charging_under_uncertainty.pptx"
OUT = ROOT / "report" / "presentation" / "charging_under_uncertainty_video.pptx"
DOTS = ROOT / "results" / "figures" / "final_peak_distributions.png"

ARTIFACT_URL = "https://claude.ai/artifact/7YCdTyUDZhvHvGg3ETaZbH?sk=Bh8qPld5FRSxOt9cC9CQvQ"
VIDEO_URL = "https://drive.google.com/file/d/1GFV5wNdfHTkJFgKARtqXD4W0IqLDrW2h/view?usp=share_link"

INK, MUTED, MINT = RGBColor(0x10, 0x2D, 0x31), RGBColor(0x59, 0x70, 0x74), RGBColor(0xB9, 0xE5, 0xD3)

# v1 slide numbers (1-based) in video order, with the artifact tab each one backs up (None = not a demo slide).
ORDER = [(1, None), (2, None), (3, None), (4, "Nominal tab"), (5, "Robust tab"), (7, "Robust tab"),
         (9, "Adaptive tab (day-ahead cap)"), (10, "Adaptive tab (day-ahead cap)"), (6, "Findings tab"), (12, None)]


def textbox(slide, x, y, w, h, text, size, color, bold=False, italic=False, align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name, r.font.size, r.font.bold, r.font.italic = "Arial", Pt(size), bold, italic
    r.font.color.rgb = color
    return tb


def link(slide, x, y, w, label: str, url: str, size: int, color) -> None:
    tb = textbox(slide, x, y, w, 0.32, label, size, color)
    tb.text_frame.paragraphs[0].runs[0].hyperlink.address = url


def set_text(slide, name: str, text: str) -> None:
    """Replace a named shape's text, keeping the formatting of its first run."""
    tf = next(sh for sh in slide.shapes if sh.name == name).text_frame
    first = tf.paragraphs[0]
    for para in tf.paragraphs[1:]:
        para._p.getparent().remove(para._p)
    for r in first.runs[1:]:
        r._r.getparent().remove(r._r)
    first.runs[0].text = text


def add_thank_you(prs, title_slide) -> None:
    """Copy the title slide's background and drawing, then swap the text."""
    s = prs.slides.add_slide(title_slide.slide_layout)
    bg = title_slide._element.cSld.find("{http://schemas.openxmlformats.org/presentationml/2006/main}bg")
    s._element.cSld.insert(0, copy.deepcopy(bg))
    for sh in title_slide.shapes:
        s.shapes._spTree.append(copy.deepcopy(sh._element))
    set_text(s, "Title", "Thank you")
    set_text(s, "Subtitle", "Questions?")
    for sh in list(s.shapes):  # drop the date and the copied artifact link; the names stay
        if sh.name == "Date" or (sh.has_text_frame and sh.text_frame.text.startswith("Interactive artifact")):
            sh._element.getparent().remove(sh._element)
    link(s, 0.71, 6.45, 7.4, "Interactive artifact: " + ARTIFACT_URL.split("//")[1], ARTIFACT_URL, 11, MINT)
    link(s, 0.71, 6.8, 7.4, "Video: " + VIDEO_URL.split("//")[1].split("?")[0], VIDEO_URL, 11, MINT)


def light_links(prs) -> None:
    """Keynote and PowerPoint draw hyperlinks in the theme's link color, which is dark here."""
    theme = prs.slide_masters[0].part.part_related_by(RT.THEME)
    xml = theme.blob.decode()
    for tag in ("hlink", "folHlink"):
        xml = re.sub(rf"<a:{tag}>.*?</a:{tag}>", f'<a:{tag}><a:srgbClr val="{MINT}"/></a:{tag}>', xml, flags=re.S)
    theme._blob = xml.encode()


def replace_text(slide, old: str, new: str) -> None:
    hits = 0
    for sh in slide.shapes:
        if sh.has_text_frame:
            for para in sh.text_frame.paragraphs:
                for r in para.runs:
                    if old in r.text:
                        r.text = r.text.replace(old, new)
                        hits += 1
    assert hits == 1, (old, hits)


def main() -> None:
    prs = Presentation(SRC)
    slides = list(prs.slides)
    sld_ids = prs.slides._sldIdLst
    id_elems = list(sld_ids)

    # Title: add the team.
    textbox(slides[0], 0.71, 5.95, 7.0, 0.36, "Alex Groiser, Janhavi Deshpande, Raymond Gong", 16, MINT)
    # Title: link the artifact used in the walkthrough.
    link(slides[0], 0.71, 6.85, 7.4, "Interactive artifact: " + ARTIFACT_URL.split("//")[1], ARTIFACT_URL, 11, MINT)

    # Perfect information: one dot per weekday instead of the bar chart.
    s4 = slides[3]
    chart = next(sh for sh in s4.shapes if sh.has_chart)
    chart._element.getparent().remove(chart._element)
    w = 8.7
    s4.shapes.add_picture(str(DOTS), Inches(0.45), Inches(2.1), width=Inches(w))

    # Recommendations: the 4.9% is a median-day figure.
    replace_text(slides[11], "91 kW realized peak with 4.9% unmet energy",
                 "91 kW realized peak with 4.9% unmet energy on the median day")

    # Tag the slides that back up each demo segment.
    for idx, tab in ORDER:
        if tab:
            textbox(slides[idx - 1], 7.9, 6.6, 4.77, 0.32, f"Live demo: artifact, {tab}", 13, MUTED,
                    italic=True, align=PP_ALIGN.RIGHT)

    # Reorder to video order and drop the slides the video does not use.
    keep = [idx for idx, _ in ORDER]
    for el in id_elems:
        sld_ids.remove(el)
    for idx in keep:
        sld_ids.append(id_elems[idx - 1])
    for i, el in enumerate(id_elems, 1):
        if i not in keep:
            prs.part.drop_rel(el.rId)

    add_thank_you(prs, slides[0])
    light_links(prs)

    prs.save(OUT)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    main()
