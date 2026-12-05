"""Build report/presentation/charging_under_uncertainty_v2.pptx from the final results.

Style follows acn/plots.py: color follows the method everywhere (optimized = blue,
uncontrolled = orange, equal sharing = aqua; FINAL_COLORS for the online policies).
Numbers come from PROJECT_GUIDE.md section 10.5 / results/final; the cadence and
robustness charts are computed from results/final/*.csv at build time.

Run from the repo root:  python report/build_deck.py
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE,
                             XL_TICK_LABEL_POSITION)
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "results" / "figures"
OUT = ROOT / "report" / "presentation" / "charging_under_uncertainty_v2.pptx"
FONT = "Arial"

# Palette (acn/plots.py)
SURFACE, INK, INK_2, GRID = "FCFCFB", "0B0B0B", "52514E", "E4E3DF"
CARD = "F0EFEB"
LP, UNC, EQ = "2A78D6", "EB6834", "1BAF7A"
DET, ROB, ADA, ADR, DAY = "6250D6", "E34948", "0D366B", "1BAF7A", "EDA100"
DARK, ICE = "0D366B", "CDE2FB"
SOURCE = "Source: team analysis of ACN-Data, NASA JPL garage, 297 weekdays, Jan 2019 – Feb 2020"

W, H = 13.333, 7.5
X0, XW = 0.6, 12.133  # left margin, content width


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


# ---------- text helpers ----------

_SUB = re.compile(r"_\{([^}]*)\}")


def _runs(p, text: str, size: float, color: str, bold: bool = False, italic: bool = False) -> None:
    """Add runs to paragraph p; `_{...}` becomes a subscript run."""
    pos = 0
    for m in list(_SUB.finditer(text)) + [None]:
        end = m.start() if m else len(text)
        chunks = [(text[pos:end], False)]
        if m:
            chunks.append((m.group(1), True))
            pos = m.end()
        for s, sub in chunks:
            if not s:
                continue
            r = p.add_run()
            r.text = s
            f = r.font
            f.name, f.size, f.bold, f.italic = FONT, Pt(size), bold, italic
            f.color.rgb = rgb(color)
            if sub:
                r._r.get_or_add_rPr().set("baseline", "-25000")


def text(slide, x, y, w, h, paras, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, space_after=0, line=None, name=None):
    """paras: str or list of str / (str, dict) where dict overrides size/color/bold/italic."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [paras]
    for i, item in enumerate(paras):
        s, o = (item, {}) if isinstance(item, str) else item
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = o.get("align", align)
        p.space_after = Pt(o.get("space_after", space_after))
        if line:
            p.line_spacing = line
        _runs(p, s, o.get("size", size), o.get("color", color), o.get("bold", bold), o.get("italic", False))
    return tb


def box(slide, x, y, w, h, fill=CARD, shape=MSO_SHAPE.ROUNDED_RECTANGLE, line=None, radius=0.06):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(fill)
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(1)
    else:
        s.line.fill.background()
    style = s._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}style")
    if style is not None:  # drop the theme style reference: it adds a drop shadow
        s._element.remove(style)
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    return s


def dot(slide, x, y, d, color, label=None, label_color="FFFFFF", size=14):
    s = box(slide, x, y, d, d, fill=color, shape=MSO_SHAPE.OVAL)
    if label:
        tf = s.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        _runs(p, label, size, label_color, bold=True)
    return s


def picture(slide, name, x, y, w=None, h=None):
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(str(FIG / f"{name}.png"), Inches(x), Inches(y), **kw)


# ---------- slide frames ----------

def background(slide, color):
    f = slide.background.fill
    f.solid()
    f.fore_color.rgb = rgb(color)


def content_slide(prs, n, title, subtitle=None, source=SOURCE, notes=None):
    s = prs.slides.add_slide(prs.slide_layouts[5])  # Title Only: keeps a real title for outline/a11y
    background(s, SURFACE)
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Inches(X0), Inches(0.42), Inches(XW), Inches(0.62)
    tf = t.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    _runs(p, title, 30, INK, bold=True)
    if subtitle:
        text(s, X0, 1.08, XW, 0.4, subtitle, size=16, color=INK_2)
    if source:
        text(s, X0, 7.0, 10.5, 0.25, source, size=10, color=INK_2)
    text(s, W - X0 - 0.6, 7.0, 0.6, 0.25, str(n), size=10, color=INK_2, align=PP_ALIGN.RIGHT)
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def dark_slide(prs, title, notes=None):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    background(s, DARK)
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Inches(X0), Inches(0.6), Inches(XW), Inches(0.9)
    tf = t.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.word_wrap = True
    tf.paragraphs[0].alignment = PP_ALIGN.LEFT
    _runs(tf.paragraphs[0], title, 36, "FFFFFF", bold=True)
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


# ---------- chart helpers ----------

def _style_axes(chart, size=12):
    chart.font.name = FONT
    chart.font.size = Pt(size)
    chart.font.color.rgb = rgb(INK_2)
    for ax in (chart.category_axis, chart.value_axis):
        ax.format.line.color.rgb = rgb(GRID)
        ax.tick_labels.font.size = Pt(size)
        ax.tick_labels.font.color.rgb = rgb(INK_2)
    chart.value_axis.major_gridlines.format.line.color.rgb = rgb(GRID)
    chart.value_axis.major_gridlines.format.line.width = Pt(0.6)


def _chart_title(chart, s, size=14):
    chart.has_title = True
    tf = chart.chart_title.text_frame
    tf.text = s
    r = tf.paragraphs[0].runs[0]
    r.font.size, r.font.bold, r.font.name = Pt(size), True, FONT
    r.font.color.rgb = rgb(INK)


def _axis_title(axis, s, size=12):
    axis.has_title = True
    tf = axis.axis_title.text_frame
    tf.text = s
    r = tf.paragraphs[0].runs[0]
    r.font.size, r.font.bold, r.font.name = Pt(size), False, FONT
    r.font.color.rgb = rgb(INK_2)


def _no_autofit(chart):
    """Remove the gray plot-area fill some viewers add."""
    pa = chart._chartSpace.chart.plotArea
    sppr = pa.find("{http://schemas.openxmlformats.org/drawingml/2006/chart}spPr")
    if sppr is None:
        sppr = etree.SubElement(pa, "{http://schemas.openxmlformats.org/drawingml/2006/chart}spPr")
    etree.SubElement(sppr, "{http://schemas.openxmlformats.org/drawingml/2006/main}noFill")


def paired_bar(slide, x, y, w, h, title, cats, fast, slow, colors, fmt, axis_max, hide_cats=False):
    """Horizontal clustered bars: gray = hourly, blue = every 15 min (series-level colors: Keynote drops per-point fills)."""
    cd = CategoryChartData()
    cd.categories = cats
    cd.add_series("Hourly", slow)
    cd.add_series("Every 15 min", fast)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    _style_axes(ch)
    _chart_title(ch, title)
    ch.has_legend = False
    ch.category_axis.reverse_order = True
    ch.category_axis.format.line.color.rgb = rgb(GRID)
    ch.value_axis.maximum_scale = axis_max
    ch.value_axis.minimum_scale = 0
    ch.value_axis.has_major_gridlines = True
    ch.value_axis.tick_labels.number_format = "0"
    ch.value_axis.tick_labels.number_format_is_linked = False
    plot = ch.plots[0]
    plot.gap_width = 45
    plot.overlap = 0
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = fmt, False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size, dl.font.name = Pt(12), FONT
    dl.font.color.rgb = rgb(INK)
    for ser, c in zip(plot.series, ["BDBCB7", LP]):
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = rgb(c)
    ch.value_axis.major_unit = axis_max / 5 if axis_max % 5 == 0 else axis_max / 4
    if hide_cats:
        ch.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.NONE
    _no_autofit(ch)
    return ch


# ---------- data ----------

def load_final() -> pd.DataFrame:
    df = pd.concat(pd.read_csv(f) for f in sorted((ROOT / "results" / "final").glob("final_*.csv")))
    g = df.groupby("policy").agg(peak=("peak_kw", "median"), unmet=("unmet_frac", "median"))
    g["unmet"] *= 100
    return g


# ---------- slides ----------

def s_title(prs):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    background(s, DARK)
    text(s, X0, 0.9, 7.4, 0.3, "15.C57 OPTIMIZATION METHODS  ·  TERM PROJECT", size=12, color=ICE, bold=True)
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Inches(X0), Inches(1.6), Inches(7.4), Inches(1.9)
    tf = t.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.paragraphs[0].alignment = PP_ALIGN.LEFT
    _runs(tf.paragraphs[0], "Charging under uncertainty", 54, "FFFFFF", bold=True)
    text(s, X0, 3.65, 7.0, 1.0,
         "Peak-minimizing EV charging at a workplace garage, and how much of the gain "
         "survives real-world uncertainty", size=20, color=ICE, line=1.1)
    text(s, X0, 6.2, 7.0, 0.6, ["Alex Groiser, Janhavi Deshpande, Raymond Gong", ("December 2026", {"color": ICE})], size=14, color="FFFFFF")
    # right panel: the headline
    box(s, 8.55, 1.0, 4.2, 5.5, fill="12407A", radius=0.04)
    text(s, 8.95, 1.45, 3.5, 0.3, "THE HEADLINE", size=12, color=ICE, bold=True)
    text(s, 8.95, 1.95, 3.5, 1.3, "214 → 91 kW", size=40, color="FFFFFF", bold=True)
    text(s, 8.95, 2.85, 3.5, 0.9, "median daily peak: uncontrolled vs. a day-ahead cap shared fairly",
         size=14, color=ICE, line=1.1)
    text(s, 8.95, 4.1, 3.5, 0.8, "87%", size=40, color="FFFFFF", bold=True)
    text(s, 8.95, 4.95, 3.5, 0.9, "of charging sessions still fully served, with no reliance on drivers' "
         "stated departure times", size=14, color=ICE, line=1.1)
    s.notes_slide.notes_text_frame.text = (
        "Hi, we're [names]. Picture a company garage where seventy employees plug in their electric cars every "
        "morning. If every car charges at full speed on arrival, power demand spikes, and the company must build "
        "and pay for that one spike. Our question: how much smaller can that spike be, while everyone still "
        "drives home charged?")


def s_problem(prs, n):
    s = content_slide(prs, n, "Cars sit for hours, yet all start charging at once",
                      "One real weekday at the JPL garage: Monday 23 September 2019, 79 cars", notes=(
                          "The opportunity: a typical car sits seven to nine hours but needs only a couple of hours "
                          "of charging. Orange is what happens today, everyone at full speed on arrival. Blue is the "
                          "same energy, scheduled."))
    picture(s, "final_typical_day", X0, 1.6, w=7.6)
    x = 8.75
    text(s, x, 1.75, 4.0, 0.7, "7–9 h", size=40, color=INK, bold=True)
    text(s, x, 2.5, 4.0, 0.5, "typical time a car stays plugged in, far longer than it needs to charge",
         size=14, color=INK_2)
    dot(s, x, 3.48, 0.22, UNC)
    text(s, x + 0.35, 3.3, 3.6, 0.6, "199 kW", size=32, color=UNC, bold=True)
    text(s, x + 0.35, 3.95, 3.6, 0.4, "uncontrolled spike, 07:00–09:00", size=14, color=INK_2)
    dot(s, x, 4.68, 0.22, LP)
    text(s, x + 0.35, 4.5, 3.6, 0.6, "84 kW", size=32, color=LP, bold=True)
    text(s, x + 0.35, 5.15, 3.6, 0.4, "same energy, optimally scheduled", size=14, color=INK_2)
    box(s, x, 5.85, 3.98, 0.9)
    text(s, x + 0.2, 5.95, 3.6, 0.7,
         "How much can scheduling cut the peak, and how much survives real-world uncertainty?",
         size=14, color=INK, bold=True, anchor=MSO_ANCHOR.MIDDLE)


def s_data(prs, n):
    s = content_slide(prs, n, "Real data, real chaos: three measured uncertainties",
                      "ACN-Data, NASA JPL garage · 297 weekdays · 19,722 charging sessions · Jan 2019 – Feb 2020",
                      notes=(
                          "We used real data from a NASA JPL parking garage: about three hundred weekdays and twenty "
                          "thousand charging sessions. It's messy in human ways. When drivers tell the app when "
                          "they'll leave, they're off by more than two hours forty percent of the time, and a third "
                          "leave earlier than they said. They ask for more energy than they take. And every other "
                          "Friday the garage is half empty."))
    picture(s, "final_departure_error", X0, 1.75, w=6.9)
    text(s, X0, 5.2, 6.9, 0.6, "Long tails both ways: a peak-minimizer that defers charging is exposed to every "
         "early leaver.", size=14, color=INK_2)
    cards = [
        ("DEPARTURES", "39%", "of stated departure times are off by more than 2 h; 35% of drivers leave earlier "
         "than stated"),
        ("ENERGY", "0.62", "of the energy they request is what drivers actually take; we forecast it from past data"),
        ("ARRIVALS", "5.4", "variance / mean of daily arrivals (Poisson = 1): quiet alternate Fridays, busy and "
         "quiet days mixed"),
    ]
    x, y, w, h = 7.9, 1.75, 4.83, 1.55
    for i, (k, big, desc) in enumerate(cards):
        yy = y + i * (h + 0.22)
        box(s, x, yy, w, h)
        text(s, x + 0.25, yy + 0.18, 1.6, 0.3, k, size=12, color=INK_2, bold=True)
        text(s, x + 0.25, yy + 0.45, 1.6, 0.8, big, size=36, color=LP, bold=True)
        text(s, x + 1.85, yy + 0.2, w - 2.05, h - 0.35, desc, size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)


def s_model(prs, n):
    s = content_slide(prs, n, "The model: a peak-minimizing LP in 15-minute slots",
                      "Choose each car's charging rate in each slot so that the site's peak is as low as possible",
                      notes=(
                          "Backup slide for the video: skip the formula. Decision r_it = power to car i in slot t. "
                          "a_it is the fraction of the slot the car is plugged in; p_i the car's own maximum rate, "
                          "estimated from its history. The minimum-progress constraint is a continuous stand-in for a "
                          "6 A minimum rate: without it 45% of cars fall behind the 6 A pace, with it none do. An exact "
                          "'off or at least 6 A' rule needs binary variables (a MIP)."))
    box(s, X0, 1.75, 7.4, 4.95)
    text(s, X0 + 0.35, 1.95, 6.8, 0.4, "OFFLINE LP (THE ORACLE)", size=12, color=INK_2, bold=True)
    rows = [
        ("min  P", "", True),
        ("Σ_{i} r_{it} ≤ P", "site power stays under the peak, every slot t", False),
        ("Σ_{t} r_{it} Δt = E_{i}", "every car gets its energy before it leaves", False),
        ("0 ≤ r_{it} ≤ a_{it} p_{i}", "only while plugged in, at most the car's own rate", False),
        ("Σ_{s≤t} r_{is} Δt ≥ min(E_{i}, 1.25 kW × h plugged in)", "minimum-progress guarantee (6 A)", False),
    ]
    yy = 2.45
    for f, desc, head in rows:
        text(s, X0 + 0.35, yy, 6.8, 0.45, f, size=22 if head else 18, color=LP if head else INK, bold=head)
        if desc:
            text(s, X0 + 0.35, yy + 0.42, 6.8, 0.3, desc, size=14, color=INK_2)
        yy += 0.6 if head else 0.8
    text(s, X0 + 0.35, 6.2, 6.8, 0.5, "a_{it}: share of slot t plugged in · p_{i}: car's rate from its history · "
         "Δt = 15 min", size=12, color=INK_2)
    x = 8.4
    text(s, x, 1.8, 4.3, 0.4, "Benchmarks", size=20, color=INK, bold=True)
    for i, (c, name, desc) in enumerate([
        (UNC, "Uncontrolled", "every car charges at full speed from plug-in; today's default"),
        (EQ, "Equal sharing", "a site power cap split equally among cars still charging"),
        (LP, "Optimized (LP)", "the model on the left; with perfect information it is the oracle"),
    ]):
        yy = 2.45 + i * 1.05
        dot(s, x, yy + 0.06, 0.28, c)
        text(s, x + 0.45, yy, 3.85, 0.35, name, size=16, color=INK, bold=True)
        text(s, x + 0.45, yy + 0.36, 3.85, 0.6, desc, size=14, color=INK_2)
    box(s, x, 5.7, 4.33, 1.0, fill="E7F0FB")
    text(s, x + 0.2, 5.8, 3.95, 0.8, "Solved with PuLP + HiGHS. Online, the same LP is re-solved every 15 min "
         "with forecasts in place of the unknown future.", size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)


def s_oracle(prs, n):
    s = content_slide(prs, n, "With perfect information, the peak falls by 58%",
                      "Peak needed to deliver every car's energy (with the 6 A progress guarantee), one dot per weekday",
                      notes=(
                          "We built an optimization model that decides how fast each car charges every fifteen "
                          "minutes, keeping the site's peak as low as possible while every car gets its energy and "
                          "keeps up a minimum charging pace. If you knew the whole day in advance, the peak would drop "
                          "from 210 kilowatts to 86, nearly sixty percent, on essentially every day. "
                          "(This figure comes from the sensitivity run; the final simulation's uncontrolled median is "
                          "214 kW.)"))
    picture(s, "final_peak_distributions", X0, 1.75, w=8.3)
    x = 9.3
    text(s, x, 1.85, 3.4, 0.9, "57.6%", size=54, color=LP, bold=True)
    text(s, x, 2.85, 3.4, 0.6, "median peak reduction vs. uncontrolled (95% CI 56.7–58.0%)", size=14, color=INK_2)
    text(s, x, 3.75, 3.4, 0.5, "210 → 86 kW", size=28, color=INK, bold=True)
    text(s, x, 4.3, 3.4, 0.4, "median daily peak", size=14, color=INK_2)
    text(s, x, 4.95, 3.4, 0.5, "296 / 297", size=28, color=INK, bold=True)
    text(s, x, 5.5, 3.4, 0.6, "weekdays where optimized ≤ equal sharing ≤ uncontrolled", size=14, color=INK_2)
    text(s, X0, 6.2, 8.3, 0.5, "An upper bound: it assumes the whole day is known at 03:00.",
         size=14, color=INK, bold=True)


def s_policies(prs, n):
    s = content_slide(prs, n, "We replayed each day as an operator would have seen it",
                      "Every 15 minutes the controller sees only what an operator would know at that moment",
                      notes=(
                          "But no operator knows the future. So we replayed every day realistically, using only what an "
                          "operator would know at that moment, learned from past weeks. We tried several strategies. "
                          "First, trust what drivers type in. Second, a robust version that plans for drivers leaving "
                          "earlier than usual. Third, an adaptive version that looks at how the rest of the day went on "
                          "recent weeks, to leave room for cars that haven't arrived yet. Fourth, plan a cap once a day."))
    # information strip
    items = [("Knows", "cars already plugged in · driver's stated departure · forecasts of energy and charging rate "
                       "(past sessions only)"),
             ("Reality", "cars arrive unannounced and leave at their actual time; what they lack is unmet energy")]
    for i, (k, v) in enumerate(items):
        yy = 1.7 + i * 0.55
        text(s, X0, yy, 1.2, 0.4, k, size=16, color=INK, bold=True)
        text(s, X0 + 1.2, yy, XW - 1.2, 0.45, v, size=16, color=INK_2)
    cards = [
        (DET, "Deterministic MPC", "", "Re-plan every 15 min, trusting the driver's inputs and the forecasts"),
        (ROB, "Robust MPC", "L13–14", "Each departure and energy need lies in a per-driver uncertainty set "
         "sized by Γ"),
        (ADA, "Adaptive MPC", "L15", "Here-and-now rates, plus scenarios of the rest of the day from the last 4 "
         "same weekdays"),
        (DAY, "Day-ahead cap", "Two-stage", "At 03:00 pick one cap from recent weeks; share it equally during the day"),
    ]
    gap = 0.3
    w = (XW - 3 * gap) / 4
    for i, (c, name, tag, desc) in enumerate(cards):
        x = X0 + i * (w + gap)
        box(s, x, 3.05, w, 3.0)
        dot(s, x + 0.3, 3.35, 0.5, c, label=str(i + 1), size=16)
        if tag:
            text(s, x + 0.95, 3.48, w - 1.1, 0.3, tag, size=12, color=INK_2, bold=True)
        text(s, x + 0.3, 4.05, w - 0.5, 0.4, name, size=18, color=INK, bold=True)
        text(s, x + 0.3, 4.55, w - 0.5, 1.4, desc, size=14, color=INK_2, line=1.05)
    text(s, X0, 6.3, XW, 0.4, "References: oracle (perfect information) · uncontrolled · equal sharing with "
         "hindsight caps. Every optimization policy keeps the 6 A progress guarantee.", size=14, color=INK_2)


def s_frontier(prs, n, g):
    s = content_slide(prs, n, "Under uncertainty, one daily cap gives the best trade-off",
                      "Median daily peak vs. median share of energy not delivered, 297 weekdays; lower-left is better",
                      notes=(
                          "Here is every strategy on one chart. Horizontal: the peak. Vertical: energy drivers didn't "
                          "get. The green line is equal sharing with caps chosen in hindsight, a reference. The orange "
                          "diamond, a cap planned once a day from recent weeks and shared fairly, sits below it."))
    picture(s, "final_frontier", X0, 1.6, h=5.25)
    x = 7.6
    rows = [
        (DET, "Deterministic MPC", "det_15min"),
        (ADA, "Adaptive MPC", "adaptive_15min"),
        (ROB, "Robust MPC, Γ = 0.5", "robust_g0.5_15min"),
        (ADR, "Adaptive + robust", "adaptive_robust_g0.5_15min"),
        (DAY, "Day-ahead cap + equal sharing", "dayahead_two_stage"),
    ]
    text(s, x + 3.25, 1.75, 0.95, 0.3, "Peak", size=12, color=INK_2, bold=True, align=PP_ALIGN.RIGHT)
    text(s, x + 4.15, 1.75, 0.95, 0.3, "Unmet", size=12, color=INK_2, bold=True, align=PP_ALIGN.RIGHT)
    for i, (c, name, key) in enumerate(rows):
        yy = 2.15 + i * 0.62
        best = key == "dayahead_two_stage"
        if best:
            box(s, x - 0.15, yy - 0.12, 5.4, 0.58, fill="FBEFD3")
        dot(s, x, yy + 0.07, 0.2, c)
        text(s, x + 0.35, yy, 3.0, 0.4, name, size=14, color=INK, bold=best)
        text(s, x + 3.25, yy, 0.95, 0.4, f"{g.loc[key, 'peak']:.0f} kW", size=14, color=INK, bold=best,
             align=PP_ALIGN.RIGHT)
        text(s, x + 4.15, yy, 0.95, 0.4, f"{g.loc[key, 'unmet']:.1f}%", size=14, color=INK, bold=best,
             align=PP_ALIGN.RIGHT)
    text(s, x, 5.4, 5.1, 0.4, f"Oracle {g.loc['oracle', 'peak']:.0f} kW, 0% · uncontrolled "
         f"{g.loc['uncontrolled', 'peak']:.0f} kW, 0%", size=14, color=INK_2)
    text(s, x, 5.95, 5.1, 0.8, "The day-ahead cap beats equal sharing with hindsight caps "
         "(5.7% unmet at 91 kW, interpolated).", size=14, color=INK, bold=True)


def s_backfire(prs, n, g):
    s = content_slide(prs, n, "Trusting drivers backfires; robustness costs peak",
                      "Real-time optimizers, re-planning every 15 minutes", notes=(
                          "First lesson: trusting driver inputs backfires. The optimizer postpones charging to flatten "
                          "the peak, people leave early, and eleven percent of the energy never gets delivered. Robust "
                          "optimization fixes most of that, but every step of protection costs peak. The chart shows the "
                          "price of robustness: it never gets below the equal-sharing reference curve."))
    x, w = X0, 4.6
    box(s, x, 1.75, w, 2.15)
    text(s, x + 0.3, 1.95, w - 0.6, 0.3, "DETERMINISTIC MPC", size=12, color=DET, bold=True)
    text(s, x + 0.3, 2.3, w - 0.6, 0.9, f"{g.loc['det_15min', 'unmet']:.1f}%", size=48, color=DET, bold=True)
    text(s, x + 0.3, 3.2, w - 0.6, 0.5, f"of energy undelivered at {g.loc['det_15min', 'peak']:.0f} kW peak",
         size=14, color=INK_2)
    box(s, x, 4.05, w, 2.15)
    text(s, x + 0.3, 4.25, w - 0.6, 0.3, "ROBUST MPC, Γ = 0.5", size=12, color=ROB, bold=True)
    text(s, x + 0.3, 4.6, w - 0.6, 0.9, f"{g.loc['robust_g0.5_15min', 'unmet']:.1f}%", size=48, color=ROB, bold=True)
    d = g.loc["robust_g0.5_15min", "peak"] - g.loc["det_15min", "peak"]
    text(s, x + 0.3, 5.5, w - 0.6, 0.5, f"undelivered, for +{d:.0f} kW of peak", size=14, color=INK_2)
    text(s, X0, 6.4, w, 0.5, "Why: a peak-minimizer defers charging, so early leavers drive off short.",
         size=14, color=INK, bold=True)

    # price-of-robustness chart (native)
    cd = XyChartData()
    eq = cd.add_series("Equal sharing, hindsight caps (reference)")
    for m in ["1.0", "1.2", "1.4", "1.6", "1.8", "2.0"]:
        k = f"equal_share_x{m}"
        eq.add_data_point(g.loc[k, "peak"], g.loc[k, "unmet"])
    rob = cd.add_series("Robust MPC, Γ = 0 (deterministic), 0.5, 1, 1.5 left to right")
    for k in ["det_15min", "robust_g0.5_15min", "robust_g1_15min", "robust_g1.5_15min"]:
        rob.add_data_point(g.loc[k, "peak"], g.loc[k, "unmet"])
    gf = s.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER_LINES, Inches(5.6), Inches(1.65), Inches(7.13),
                            Inches(5.2), cd)
    ch = gf.chart
    _style_axes(ch)
    _chart_title(ch, "Price of robustness")
    _axis_title(ch.category_axis, "Median daily peak (kW)")
    _axis_title(ch.value_axis, "Median energy undelivered (%)")
    ch.category_axis.minimum_scale, ch.category_axis.maximum_scale = 80, 180
    ch.category_axis.major_unit, ch.value_axis.major_unit = 20, 2
    ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 0, 12
    ch.category_axis.has_major_gridlines = False
    for ax in (ch.category_axis, ch.value_axis):
        ax.tick_labels.number_format, ax.tick_labels.number_format_is_linked = "0", False
    ch.has_legend = True
    ch.legend.position = XL_LEGEND_POSITION.BOTTOM
    ch.legend.include_in_layout = False
    ch.legend.font.size = Pt(12)
    for ser, c in zip(ch.plots[0].series, [EQ, ROB]):
        ser.format.line.color.rgb = rgb(c)
        ser.format.line.width = Pt(2.25)
        ser.smooth = False
        ser.marker.style = XL_MARKER_STYLE.CIRCLE
        ser.marker.size = 9
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = rgb(c)
        ser.marker.format.line.color.rgb = rgb(c)
    _no_autofit(ch)


def s_adaptive(prs, n, g):
    s = content_slide(prs, n, "Adaptive scenarios help a little; departures dominate",
                      "Adaptive MPC: one decision for now, hedged over how the rest of the day went on recent weeks",
                      notes=(
                          "The TA suggested learning future demand from data. We checked whether arrivals are Poisson, "
                          "as the literature often assumes: they are not. A day-to-day variance-to-mean ratio of 5.4 "
                          "means busy and quiet days are mixed. So instead of a fitted model, the adaptive controller "
                          "uses the rest of the day as it actually happened on the last four same weekdays. Why four: "
                          "last week's same weekday alone is uncorrelated with today (-0.08) because of alternating "
                          "quiet Fridays. Adaptive lowers the peak a little; the shortfall barely moves, because "
                          "departures, not arrivals, are the binding uncertainty. Weighting the four days by how much each "
                          "resembles today so far changes nothing: two-thirds of cars are in by 8 am."))
    # scenario diagram
    box(s, X0, 1.8, 2.5, 2.9, fill=ADA)
    text(s, X0 + 0.2, 1.95, 2.1, 2.6, [("HERE AND NOW", {"size": 12, "color": ICE, "bold": True, "space_after": 6}),
                                       ("This slot's charging rates", {"size": 16, "color": "FFFFFF", "bold": True,
                                                                       "space_after": 6}),
                                       ("the same in every scenario", {"size": 14, "color": ICE})],
         anchor=MSO_ANCHOR.MIDDLE)
    for i, lab in enumerate(["1 week ago", "2 weeks ago", "3 weeks ago", "4 weeks ago"]):
        yy = 1.8 + i * 0.75
        conn = s.shapes.add_connector(1, Inches(X0 + 2.5), Inches(3.25), Inches(X0 + 3.1), Inches(yy + 0.3))
        conn.line.color.rgb = rgb(INK_2)
        conn.line.width = Pt(1)
        box(s, X0 + 3.1, yy, 3.0, 0.6)
        text(s, X0 + 3.3, yy, 2.7, 0.6, f"Rest of day as {lab}", size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)
    text(s, X0, 4.9, 6.1, 0.6, "Wait-and-see: future rates per scenario, for present cars and that scenario's "
         "future arrivals. Objective: expected peak + unmet-energy penalty.", size=14, color=INK_2)
    if "adaptive_knn_15min" in g.index:
        kp, ku = g.loc["adaptive_knn_15min", "peak"], g.loc["adaptive_knn_15min", "unmet"]
        text(s, X0, 5.75, 6.1, 1.0, [
            (f"Similarity-weighted scenarios: {kp:.0f} kW, {ku:.1f}%, no change",
             {"size": 14, "bold": True, "color": INK, "space_after": 2}),
            ("Same 4 days, re-weighted by how much each resembles today so far. Two-thirds of cars "
             "arrive by 8 am, before the day shows its type.", {"size": 13, "color": INK_2})])

    # results
    x = 7.35
    text(s, x, 1.8, 2.6, 0.8, "−2.3 kW", size=36, color=ADA, bold=True)
    text(s, x, 2.6, 2.5, 0.8, "paired median peak vs. deterministic; lower on 67% of days", size=14, color=INK_2)
    p, u = g.loc["adaptive_robust_g0.5_15min", "peak"], g.loc["adaptive_robust_g0.5_15min", "unmet"]
    text(s, x + 2.75, 1.8, 2.7, 0.8, f"{u:.1f}%", size=36, color=ADR, bold=True)
    text(s, x + 2.75, 2.6, 2.6, 0.8, f"unmet at {p:.0f} kW: adaptive + robust, the best real-time optimizer",
         size=14, color=INK_2)

    # arrival check table
    text(s, x, 3.65, 5.4, 0.4, "Are arrivals Poisson? Variance / mean of arrivals", size=14, color=INK,
         bold=True)
    rows = [("Per day, all weekdays", "5.4", "mixture of busy and quiet days"),
            ("Busy days only", "0.34", "more regular (commuters)"),
            ("06:00–09:00 wave", "3.1–4.6", "over-dispersed"),
            ("Midday", "1.0–1.5", "roughly Poisson")]
    tbl = s.shapes.add_table(len(rows), 3, Inches(x), Inches(4.1), Inches(5.38), Inches(0.4 * len(rows))).table
    for c, wd in enumerate([2.25, 0.9, 2.23]):
        tbl.columns[c].width = Inches(wd)
    for r, vals in enumerate(rows):
        for c, v in enumerate(vals):
            cell = tbl.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(CARD if r % 2 == 0 else SURFACE)
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            tf = cell.text_frame
            tf.paragraphs[0].text = ""
            _runs(tf.paragraphs[0], v, 12, INK if c < 2 else INK_2, bold=(c == 1))
            tf.paragraphs[0].alignment = PP_ALIGN.RIGHT if c == 1 else PP_ALIGN.LEFT
    tblpr = tbl._tbl.tblPr
    tblpr.set("firstRow", "0")
    tblpr.set("bandRow", "0")
    text(s, x, 5.9, 5.4, 0.8, "Not Poisson, so we use real past days as scenarios: they keep the day-type mix "
         "and the time-of-day profile.", size=14, color=INK, bold=True)


def s_cadence(prs, n, g):
    s = content_slide(prs, n, "Re-plan every 15 minutes: hourly costs 5–13 kW of peak",
                      "Median over 297 weekdays · blue = re-plan every 15 min, gray = hourly", notes=(
                          "Re-planning often matters: re-planning only once an hour is clearly worse on both peak and "
                          "delivery. Honest caveat: in our simulator a car arriving between hourly plans waits until the "
                          "next plan, so part of the hourly penalty comes from that rule. The day-ahead cap doesn't "
                          "depend on cadence at all: it plans once at 03:00."))
    keys = [("Deterministic", "det", DET), ("Adaptive", "adaptive", ADA), ("Robust Γ = 0.5", "robust_g0.5", ROB),
            ("Adaptive + robust", "adaptive_robust_g0.5", ADR)]
    cats = [k[0] for k in keys]
    cols = [k[2] for k in keys]
    pf = [round(g.loc[f"{k[1]}_15min", "peak"], 1) for k in keys]
    ph = [round(g.loc[f"{k[1]}_hourly", "peak"], 1) for k in keys]
    uf = [round(g.loc[f"{k[1]}_15min", "unmet"], 1) for k in keys]
    uh = [round(g.loc[f"{k[1]}_hourly", "unmet"], 1) for k in keys]
    paired_bar(s, X0, 1.65, 4.95, 4.6, "Median daily peak (kW)", cats, pf, ph, cols, "0", 150)
    paired_bar(s, X0 + 5.05, 1.65, 4.0, 4.6, "Energy undelivered (%)", cats, uf, uh, cols, "0.0", 16, hide_cats=True)
    x = 10.05
    box(s, x, 1.75, 2.68, 1.75, fill="FBEFD3")
    text(s, x + 0.2, 1.9, 2.3, 2.1, [("DAY-AHEAD CAP", {"size": 12, "bold": True, "color": INK_2, "space_after": 4}),
                                      (f"{g.loc['dayahead_two_stage', 'peak']:.0f} kW · "
                                       f"{g.loc['dayahead_two_stage', 'unmet']:.1f}%",
                                       {"size": 22, "bold": True, "color": INK, "space_after": 4}),
                                      ("plans once at 03:00; no cadence to choose", {"size": 14, "color": INK_2})])
    text(s, x, 3.8, 2.68, 2.0, "Caveat: cars arriving between hourly plans wait until the next plan, so part "
         "of the hourly penalty is that rule.", size=14, color=INK_2)
    text(s, X0, 6.4, 9.0, 0.4, "Adaptive + robust, paired: 15-min re-planning lowers the peak by 4.3 kW and "
         "leaves less unmet energy on 99% of days.", size=14, color=INK, bold=True)


def s_winner(prs, n, g):
    s = content_slide(prs, n, "Best overall: a cap learned from history, shared fairly",
                      "Day-ahead two-stage cap + equal sharing, evaluated causally on the same 297 weekdays", notes=(
                          "Third, and most surprising: the best strategy is the simplest to run. Once a day, look at the "
                          "same weekday over the last four weeks, choose a power cap with a two-stage stochastic model, "
                          "then simply share that cap fairly among whoever is plugged in. Why would an operator trust "
                          "this? It needs less than half the power capacity of uncontrolled charging: a cap around 93 "
                          "kilowatts instead of a 214-kilowatt peak. Eighty-seven percent of sessions are fully served. "
                          "It doesn't depend on drivers typing accurate departure times. It's fair and easy to explain, "
                          "cheap to run, and has a single knob: raise the cap a little for fewer shortfalls."))
    steps = [("Recent history", "the last 4 same weekdays, past data only"),
             ("03:00 decision", "a two-stage model picks the cap, trading peak against expected unmet energy"),
             ("During the day", "split the cap equally among cars still charging")]
    w = (XW - 2 * 0.5) / 3
    for i, (h, d) in enumerate(steps):
        x = X0 + i * (w + 0.5)
        dot(s, x, 1.8, 0.6, DAY, label=str(i + 1), size=18)
        text(s, x + 0.8, 1.8, w - 0.8, 0.6, h, size=20, color=INK, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.8, 2.45, w - 0.85, 0.9, d, size=14, color=INK_2)
        if i < 2:
            a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + w + 0.08), Inches(1.95), Inches(0.34),
                                   Inches(0.3))
            a.fill.solid()
            a.fill.fore_color.rgb = rgb(GRID)
            a.line.fill.background()
    d = g.loc["dayahead_two_stage"]
    tiles = [("93 kW", "median planned cap", INK), (f"{d['peak']:.0f} kW", "median realized peak", DAY),
             ("87%", "of sessions fully served", INK), (f"{d['unmet']:.1f}%", "of energy undelivered, median day", INK)]
    tw = (XW - 3 * 0.3) / 4
    for i, (big, lab, c) in enumerate(tiles):
        x = X0 + i * (tw + 0.3)
        box(s, x, 3.65, tw, 1.75)
        text(s, x + 0.3, 3.85, tw - 0.5, 0.9, big, size=44, color=c, bold=True)
        text(s, x + 0.3, 4.8, tw - 0.5, 0.4, lab, size=14, color=INK_2)
    text(s, X0, 5.75, XW, 0.9, [
        (f"Uncontrolled peak: {g.loc['uncontrolled', 'peak']:.0f} kW. The learned cap binds on busy days (87% of days) and "
         "needs no departure forecasts.", {"size": 16, "color": INK, "bold": True, "space_after": 4}),
        ("A single knob for the operator: raise the cap for fewer shortfalls.", {"size": 14, "color": INK_2})])


def s_monthly(prs, n):
    s = content_slide(prs, n, "The same two-stage idea sizes the monthly power contract",
                      "Train: 260 weekdays of 2019 · test: 43 weekdays, Jan–Feb 2020", notes=(
                          "The same idea sizes the monthly contract. Stage one: commit to a cap. Stage two: each day "
                          "schedules under it, with a penalty for unmet energy. The optimal cap is a quantile of the "
                          "daily-peak distribution. Planning for an average day falls short seventy percent of the time; "
                          "our two-stage plan almost never does. Within each day this planning model uses "
                          "perfect-information recourse."))
    picture(s, "final_two_stage_cap", X0, 1.7, w=6.9)
    cd = CategoryChartData()
    cd.categories = ["Mean-day plan", "Median-day plan", "Two-stage (102 kW)",
                     "Worst day (113 kW)"]
    cd.add_series("Test days short", (0.698, 0.628, 0.047, 0.0))
    gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(7.75), Inches(1.65), Inches(4.98), Inches(3.6), cd)
    ch = gf.chart
    _style_axes(ch)
    _chart_title(ch, "Test days with a shortfall")
    ch.has_legend = False
    ch.category_axis.reverse_order = True
    ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = 0, 1
    ch.value_axis.tick_labels.number_format, ch.value_axis.tick_labels.number_format_is_linked = "0%", False
    plot = ch.plots[0]
    plot.gap_width = 50
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = "0%", False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size, dl.font.name = Pt(12), FONT
    for i, c in enumerate([UNC, UNC, LP, GRID]):
        pt = plot.series[0].points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb(c if c != GRID else "A9A8A3")
    _no_autofit(ch)
    text(s, 7.75, 5.45, 4.98, 1.3, [
        ("102 kW cap: 1.0 kWh/day short on test days", {"size": 16, "bold": True, "color": INK, "space_after": 4}),
        ("vs. 106 kWh/day for the mean-day plan; 11 kW less than covering the worst day",
         {"size": 14, "color": INK_2})])


def s_tried(prs, n):
    s = content_slide(prs, n, "What didn't work, and what each dead end taught us",
                      "Exploratory runs before the final simulation",
                      source="Source: earlier runs on the same 297 JPL weekdays; numbers differ slightly from the final "
                             "causal simulation", notes=(
                          "The TA told us they want to see that we tried many things. Each of these shaped the final "
                          "design."))
    cards = [
        ("Trust stated departures", "Worse than equal sharing at the same peak (10.2% vs 3.5% unmet)",
         "Optimizers defer; deferral needs good departure data"),
        ("Ignore departures entirely", "About 50% of energy unmet at a tiny peak",
         "Some departure signal is essential"),
        ("One cautious shift for all", "5.5% unmet: helps, but crude", "Led to per-driver uncertainty sets"),
        ("Per-driver σ intervals", "Better than deterministic; still above equal sharing",
         "Departure errors are heavy-tailed (σ ≈ 2.3 h)"),
        ("Poisson arrivals", "Variance / mean of daily arrivals: 5.4", "Use real past days as scenarios"),
        ("Hourly re-planning", "+5–13 kW of peak, up to +3 points unmet", "Re-plan every 15 min"),
    ]
    gap = 0.3
    w, h = (XW - 2 * gap) / 3, 2.3
    for i, (head, what, lesson) in enumerate(cards):
        x, y = X0 + (i % 3) * (w + gap), 1.7 + (i // 3) * (h + gap)
        box(s, x, y, w, h)
        text(s, x + 0.3, y + 0.22, w - 0.6, 0.4, head, size=18, color=INK, bold=True)
        text(s, x + 0.3, y + 0.7, w - 0.6, 0.75, what, size=14, color=INK_2)
        text(s, x + 0.3, y + 1.5, w - 0.6, 0.65, "→ " + lesson, size=14, color=LP, bold=True)


def s_recommend(prs):
    s = dark_slide(prs, "Recommendations for a workplace operator", notes=(
        "Our takeaway: under real-world uncertainty, the value of optimization is in planning the right capacity from "
        "history, not in micro-managing every car. Thanks for watching!"))
    recs = [
        ("Don't deploy a peak-minimizer that trusts driver inputs",
         "it defers charging, and 11% of the energy goes undelivered"),
        ("Learn the day's cap from recent same weekdays, then share it fairly",
         "57% below uncontrolled, 87% of sessions fully served"),
        ("If optimizing in real time, add robustness and re-plan every 15 minutes",
         "adaptive + robust: 110 kW, 3.3% unmet"),
        ("Size the monthly contract with a two-stage model, not the average day",
         "the mean-day plan falls short on 70% of test days"),
    ]
    for i, (h, d) in enumerate(recs):
        y = 1.9 + i * 1.18
        dot(s, X0, y, 0.6, ICE, label=str(i + 1), label_color=DARK, size=18)
        text(s, X0 + 0.9, y - 0.02, 11.0, 0.45, h, size=22, color="FFFFFF", bold=True)
        text(s, X0 + 0.9, y + 0.45, 11.0, 0.4, d, size=16, color=ICE)
    text(s, X0, 6.75, XW, 0.4, "Optimization earns its keep in planning capacity from history, not in "
         "micro-managing every car.", size=16, color="FFFFFF", bold=True)


def s_backup(prs, n):
    s = content_slide(prs, n, "Backup: limits, related work and next steps",
                      "A simulation study of one workplace site, with explicit modelling limits",
                      source="Code and data: github.com/Raymode001/ev_charging_opti · full references in the report")
    cols = [
        ("What the results rest on", [
            "One site (JPL), pre-COVID weekdays",
            "Target = recorded delivered energy, which may be below what drivers wanted",
            "Continuous rates; minimum progress is cumulative, not a per-slot hardware minimum",
            "Energy need known at plug-in; adaptive uses K = 4 scenarios of arrivals only",
        ]),
        ("Related work", [
            "ACN-Data and the Adaptive Charging Network: data and a deployed MPC scheduler [Lee et al. 2018–2021]",
            "Online LPs for EV charging [Caltech 2017]; scenario-based departures [Tucker 2022; Puech 2024]",
            "Demand-charge stochastic programs [Lee 2020; Chen et al., OR 2024]",
            "Ours: deterministic, robust, adaptive and re-planning cadences in one causal simulation on 297 real days",
        ]),
        ("Next steps", [
            "Departure scenarios inside the adaptive model: hedge the binding uncertainty",
            "Validate the causal replay at Caltech",
            "Discrete (MIP) charger pilot signals",
            "Event-triggered re-planning; time-of-use prices and the monthly demand charge",
        ]),
    ]
    gap = 0.3
    w = (XW - 2 * gap) / 3
    for i, (h, items) in enumerate(cols):
        x = X0 + i * (w + gap)
        box(s, x, 1.7, w, 5.05)
        text(s, x + 0.3, 1.9, w - 0.6, 0.4, h, size=18, color=INK, bold=True)
        tb = text(s, x + 0.3, 2.45, w - 0.6, 4.2, [(t, {"space_after": 9}) for t in items], size=14, color=INK_2)
        for p in tb.text_frame.paragraphs:  # real bullets, hanging indent
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(Emu(Inches(0.22))))
            pPr.set("indent", str(-Emu(Inches(0.22))))
            bu = etree.SubElement(pPr, "{http://schemas.openxmlformats.org/drawingml/2006/main}buChar")
            bu.set("char", "•")


def register_notes_master(prs) -> None:
    """python-pptx adds the notes-master part but no <p:notesMasterIdLst>; Keynote crashes on import without it."""
    P = "http://schemas.openxmlformats.org/presentationml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pres = prs.part._element
    if pres.find(f"{{{P}}}notesMasterIdLst") is not None:
        return
    rid = next((r.rId for r in prs.part.rels.values() if r.reltype.endswith("/notesMaster")), None)
    if rid is None:
        return
    lst = etree.Element(f"{{{P}}}notesMasterIdLst")
    etree.SubElement(lst, f"{{{P}}}notesMasterId").set(f"{{{R}}}id", rid)
    pres.find(f"{{{P}}}sldMasterIdLst").addnext(lst)  # schema order: right after sldMasterIdLst


def main() -> None:
    g = load_final()
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    prs.core_properties.title = "Charging under uncertainty"
    s_title(prs)
    builders = [s_problem, s_data, s_model, s_oracle, s_policies,
                lambda p, n: s_frontier(p, n, g), lambda p, n: s_backfire(p, n, g),
                lambda p, n: s_adaptive(p, n, g), lambda p, n: s_cadence(p, n, g),
                lambda p, n: s_winner(p, n, g), s_monthly, s_tried]
    for i, b in enumerate(builders, start=2):
        b(prs, i)
    s_recommend(prs)
    s_backup(prs, len(builders) + 3)
    register_notes_master(prs)
    prs.save(OUT)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    main()
