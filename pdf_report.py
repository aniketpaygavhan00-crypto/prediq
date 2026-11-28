"""PDF reports (ReportLab): one student, the whole class, or class + every student."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

CAT = {"Excellent": "#10b981", "Good": "#3b82f6", "Average": "#d99a00", "Needs Support": "#ef4444", "No data": "#94a3b8"}
INDIGO = colors.HexColor("#312e81")
_ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=_ss["Title"], alignment=0, fontSize=20, textColor=INDIGO, spaceAfter=4)
H2 = ParagraphStyle("H2", parent=_ss["Heading2"], fontSize=12, textColor=INDIGO, spaceBefore=10, spaceAfter=4)
BODY = ParagraphStyle("B", parent=_ss["BodyText"], fontSize=9.5, leading=13)
SMALL = ParagraphStyle("S", parent=BODY, fontSize=8, textColor=colors.grey)


def P(text, style=BODY):
    return Paragraph(escape(str(text)), style)


def _table(data, widths, extra=()):
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), INDIGO), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f6fb")]),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), *extra]))
    return t


def _hist(hist):
    d = Drawing(170 * mm, 45 * mm)
    c = VerticalBarChart()
    c.x, c.y, c.width, c.height = 12, 18, 165 * mm - 20, 45 * mm - 28
    c.data = [hist]
    c.categoryAxis.categoryNames = [f"{i * 10}-{i * 10 + 9 if i < 9 else 100}" for i in range(10)]
    c.categoryAxis.labels.fontSize = 7
    c.valueAxis.valueMin, c.valueAxis.valueStep = 0, max(1, max(hist) // 4 or 1)
    c.valueAxis.labels.fontSize = 7
    c.bars[0].fillColor = colors.HexColor("#6366f1")
    d.add(c)
    return d


def _class(r):
    sm = r["summary"]
    out = [P("Class Performance Report", H1),
           P(f"{sm['total']} students | class average index {sm['class_avg']} | {sm['support']} need support | "
             f"attendance requirement {r['threshold']:.0f}%", SMALL), Spacer(1, 6), P("Performance categories", H2)]
    cats = [[k, v, f"{v / sm['total'] * 100:.0f}%"] for k, v in sm["cats"].items() if v or k != "No data"]
    out.append(_table([["Category", "Students", "Share"], *cats], [60 * mm, 30 * mm, 30 * mm],
                      [("TEXTCOLOR", (0, i + 1), (0, i + 1), colors.HexColor(CAT[c[0]])) for i, c in enumerate(cats)]))
    out += [P("Class average by parameter", H2),
            _table([["Parameter", "Average"], *[[k, f"{v:.1f}"] for k, v in sm["param_avgs"].items()]], [80 * mm, 30 * mm]),
            P("Score distribution (number of students per index band)", H2), _hist(sm["hist"])]
    ranked = sorted((s for s in r["students"] if s["index"] is not None), key=lambda s: -s["index"])
    row = lambda s: [s["rank"], s["roll"], s["name"], s["index"], s["category"]]
    out += [P("Top performers", H2), _table([["Rank", "Roll", "Student", "Index", "Category"], *map(row, ranked[:5])],
                                            [15 * mm, 22 * mm, 70 * mm, 22 * mm, 35 * mm])]
    need = [s for s in r["students"] if s["support"]]
    if need:
        out += [P(f"Students who may need academic support ({len(need)})", H2),
                _table([["Roll", "Student", "Index", "Category", "Attendance"],
                        *[[s["roll"], s["name"], s["index"], s["category"], f"{s['attendance']:.0f}%" if s["attendance"] is not None else "-"]
                          for s in sorted(need, key=lambda s: s["index"] or 0)]], [22 * mm, 70 * mm, 22 * mm, 35 * mm, 25 * mm])]
    return out


def _student(r, s):
    col = colors.HexColor(CAT[s["category"]])
    out = [P(f"Student Report: {s['name']} ({s['roll']})", H1),
           Table([[f"{s['category']}   |   Index {s['index'] if s['index'] is not None else '-'}   |   Rank {s['rank'] or '-'} of {r['summary']['total']}"]],
                 style=[("BACKGROUND", (0, 0), (-1, -1), col), ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                        ("FONTSIZE", (0, 0), (-1, -1), 11), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]),
           Spacer(1, 6), _table([["Parameter", "Result", "Class average"],
                                 *[[p["label"], p["text"], f"{p['avg']:.0f}" if p["avg"] is not None else "-"] for p in s["params"]]],
                                [70 * mm, 45 * mm, 45 * mm]),
           P("Analysis", H2), P(s["headline"]), P(s["analysis"])]
    note = f"Prediction by: {s['source']}" + (f" (confidence {s['confidence']}%)" if s["confidence"] else "")
    out.append(P(note, SMALL))
    low = [x for x in s["subjects"].items() if len(s["subjects"]) > 1]
    if low:
        out += [P("Attendance by subject", H2),
                _table([["Subject", "Attendance"], *[[k, f"{d['pct']:.0f}%"] for k, d in low]], [70 * mm, 40 * mm],
                       [("TEXTCOLOR", (1, i + 1), (1, i + 1), colors.red) for i, (_, d) in enumerate(low) if d["pct"] < r["threshold"]])]
    out.append(P("Preparation plan", H2))
    for when in ("This week", "Next 2-4 weeks", "Before exams"):
        items = [a for a in s["actions"] if a["when"] == when]
        if items:
            out.append(P(when, ParagraphStyle("w", parent=BODY, fontName="Helvetica-Bold", spaceBefore=4)))
            out += [Paragraph(f"<b>[{escape(a['priority'])}]</b> {escape(a['text'])}", BODY, bulletText="-") for a in items]
    return out


def build_pdf(result, students=None, include_class=False) -> BytesIO:
    story = _class(result) if include_class else []
    for s in students or []:
        if story:
            story.append(PageBreak())
        story += _student(result, s)
    buf = BytesIO()

    logo = Path(__file__).parent / "static" / "prediq-logo-pdf.png"

    def footer(canvas, doc):
        if logo.exists():
            w, h = ImageReader(str(logo)).getSize()
            canvas.drawImage(str(logo), 18 * mm, A4[1] - 15 * mm, width=34 * mm, height=34 * mm * h / w, mask="auto")
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(18 * mm, 10 * mm, "PREDIQ - student performance report")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")

    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=24 * mm,
                      bottomMargin=18 * mm, title="PREDIQ student report", author="PREDIQ").build(story, onFirstPage=footer, onLaterPages=footer)
    buf.seek(0)
    return buf
