"""Fonts, styles and drawing helpers shared by the report generators."""
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

pdfmetrics.registerFont(TTFont("JP", "/mnt/c/Windows/Fonts/BIZ-UDGothicR.ttc", subfontIndex=0))
pdfmetrics.registerFont(TTFont("JPB", "/mnt/c/Windows/Fonts/BIZ-UDGothicB.ttc", subfontIndex=0))
pdfmetrics.registerFontFamily("JP", normal="JP", bold="JPB", italic="JP", boldItalic="JPB")

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#52606d")
ACCENT = colors.HexColor("#1d4e89")
LINE = colors.HexColor("#c8d1db")
HEAD_BG = colors.HexColor("#e8eef5")
OK = colors.HexColor("#1e7b4a")
WARN = colors.HexColor("#a35d00")

base = dict(fontName="JP", textColor=INK, wordWrap="CJK")


def st(name, **kw):
    return ParagraphStyle(name, **{**base, **kw})


S = {
    "title": st("title", fontName="JPB", fontSize=22, leading=30, textColor=ACCENT),
    "subtitle": st("subtitle", fontSize=12, leading=18, textColor=MUTED),
    "h1": st("h1", fontName="JPB", keepWithNext=1, fontSize=15, leading=21, textColor=ACCENT, spaceBefore=6, spaceAfter=6),
    "h2": st("h2", fontName="JPB", keepWithNext=1, fontSize=11.5, leading=17, spaceBefore=8, spaceAfter=3),
    "body": st("body", fontSize=9.5, leading=15, spaceAfter=4),
    "bullet": st("bullet", fontSize=9.5, leading=15, leftIndent=12, bulletIndent=2, spaceAfter=1),
    "cell": st("cell", fontSize=8.3, leading=12),
    "cellb": st("cellb", fontName="JPB", fontSize=8.3, leading=12),
    "note": st("note", fontSize=8, leading=12, textColor=MUTED),
    "code": st("code", fontSize=8, leading=11.5, textColor=INK, backColor=colors.HexColor("#f3f5f7"), borderPadding=4, leftIndent=4, rightIndent=4, spaceAfter=6),
}

story = []


def h1(text):
    story.append(Paragraph(text, S["h1"]))


def h2(text):
    story.append(Paragraph(text, S["h2"]))


def p(text):
    story.append(Paragraph(text, S["body"]))


def bullets(items):
    for item in items:
        story.append(Paragraph(item, S["bullet"], bulletText="•"))
    story.append(Spacer(1, 3))


def note(text):
    story.append(Paragraph(text, S["note"]))


def table(rows, widths, header=True, bold_first_col=False):
    data = []
    for r, row in enumerate(rows):
        cells = []
        for c, value in enumerate(row):
            style = S["cellb"] if (header and r == 0) or (bold_first_col and c == 0) else S["cell"]
            cells.append(Paragraph(str(value), style))
        data.append(cells)
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), HEAD_BG))
    t.setStyle(TableStyle(style))
    story.append(t)
    story.append(Spacer(1, 6))


def box(d, x, y, w, h, label, sub=None, fill="#ffffff", stroke="#1d4e89", dash=None):
    d.add(Rect(x, y, w, h, rx=4, ry=4, fillColor=colors.HexColor(fill), strokeColor=colors.HexColor(stroke), strokeWidth=1, strokeDashArray=dash))
    if sub:
        d.add(String(x + w / 2, y + h / 2 + 2, label, fontName="JPB", fontSize=8, textAnchor="middle", fillColor=INK))
        d.add(String(x + w / 2, y + h / 2 - 8, sub, fontName="JP", fontSize=6.5, textAnchor="middle", fillColor=MUTED))
    else:
        d.add(String(x + w / 2, y + h / 2 - 3, label, fontName="JPB", fontSize=8, textAnchor="middle", fillColor=INK))


def arrow(d, x1, y1, x2, y2, label=None, color="#52606d", lx=0, ly=4):
    c = colors.HexColor(color)
    d.add(Line(x1, y1, x2, y2, strokeColor=c, strokeWidth=1))
    import math

    a = math.atan2(y2 - y1, x2 - x1)
    s = 5
    d.add(Polygon([x2, y2, x2 - s * math.cos(a - 0.4), y2 - s * math.sin(a - 0.4), x2 - s * math.cos(a + 0.4), y2 - s * math.sin(a + 0.4)], fillColor=c, strokeColor=c))
    if label:
        d.add(String((x1 + x2) / 2 + lx, (y1 + y2) / 2 + ly, label, fontName="JP", fontSize=6.5, textAnchor="middle", fillColor=MUTED))


def label(d, x, y, text, size=6.5, bold=False, anchor="start", color=None):
    d.add(String(x, y, text, fontName="JPB" if bold else "JP", fontSize=size, textAnchor=anchor, fillColor=color or MUTED))

