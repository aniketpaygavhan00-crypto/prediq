"""Excel exports: the analysis report and the blank input template."""
from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

FILL = {"Excellent": "A7F3D0", "Good": "BFDBFE", "Average": "FDE68A", "Needs Support": "FECACA", "No data": "E5E7EB"}
HEAD = PatternFill("solid", fgColor="312E81")


def _header(ws, titles, freeze="C2"):
    ws.append(titles)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HEAD
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = freeze


def _widths(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _buf(wb):
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def build_report(result: dict) -> BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "Class Summary"
    extra = result["labels"] if len(result["labels"]) > 1 else []
    _header(ws, ["Roll No", "Student", "Rank", "Index", "Category", "Attendance %", "Internal %", "Previous Sem",
                 "Assignment %", "Attendance status", "Needs support", *extra], "C2")
    for s in result["students"]:
        ws.append([s["roll"], s["name"], s["rank"], s["index"], s["category"], s["attendance"], s["internal_pct"],
                   s["previous"], s["assignment"], s["risk"], "Yes" if s["support"] else "No",
                   *[s["subjects"].get(l, {}).get("pct") for l in extra]])
        ws.cell(ws.max_row, 5).fill = PatternFill("solid", fgColor=FILL[s["category"]])
        if s["support"]:
            ws.cell(ws.max_row, 11).font = Font(bold=True, color="B91C1C")
    _widths(ws, [9, 28, 7, 9, 15, 13, 11, 13, 13, 16, 14, *[11] * len(extra)])
    ws.auto_filter.ref = ws.dimensions

    plans = wb.create_sheet("Action Plans")
    _header(plans, ["Roll No", "Student", "Category", "When", "Priority", "What to do"])
    for s in result["students"]:
        for a in s["actions"]:
            plans.append([s["roll"], s["name"], s["category"], a["when"], a["priority"], a["text"]])
            plans.cell(plans.max_row, 6).alignment = Alignment(wrap_text=True, vertical="top")
    _widths(plans, [9, 28, 15, 16, 10, 110])
    plans.auto_filter.ref = plans.dimensions

    sm = result["summary"]
    info = wb.create_sheet("Overview")
    rows = [("Students", sm["total"]), ("Class average index", sm["class_avg"]), ("Students needing support", sm["support"]),
            ("Attendance requirement (%)", result["threshold"]), *[(f"Category: {k}", v) for k, v in sm["cats"].items()],
            *[(f"Average {k}", v) for k, v in sm["param_avgs"].items()]]
    for row in rows:
        info.append(row)
    _widths(info, [30, 14])
    return _buf(wb)


def build_template() -> BytesIO:
    """Blank input sheet with the five example students and input validation."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Students"
    _header(ws, ["Roll No", "Name", "Attendance %", "Internal Marks", "Previous Sem Marks", "Assignment %"], "A2")
    for r in [(101, "Rahul", 85, 36, 78, 90), (102, "Priya", 92, 38, 88, 95), (103, "Amit", 60, 22, 55, 65),
              (104, "Sneha", 75, 30, 70, 80), (105, "Kiran", 45, 15, 40, 50)]:
        ws.append(r)
    for col, hi in (("C", 100), ("D", 40), ("E", 100), ("F", 100)):
        dv = DataValidation(type="decimal", operator="between", formula1="0", formula2=str(hi), allow_blank=True,
                            errorTitle="Out of range", error=f"Enter a value between 0 and {hi}.")
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}500")
    _widths(ws, [10, 26, 15, 16, 20, 15])
    guide = wb.create_sheet("Instructions")
    for line in ["Replace the 5 sample rows with your students (one row per student).",
                 "Attendance %, Previous Sem Marks and Assignment % are out of 100.",
                 "Internal Marks are out of 40 (change the limit on the upload page if yours differs).",
                 "Blank cells are allowed; the student is then scored on the data that is present.",
                 "Save as .xlsx and upload it."]:
        guide.append([line])
    guide.column_dimensions["A"].width = 100
    return _buf(wb)
