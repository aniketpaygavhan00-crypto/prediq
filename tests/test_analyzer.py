import sys
from pathlib import Path

import pytest
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyzer import ParseError, analyse_workbook, classes_needed  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def make_register(tmp_path, held_row=True, values=((15, 20), (10, 20))):
    wb = Workbook(); ws = wb.active
    ws.append(["SUBJECT", None, "DWDM", None, "Seminar", "Total", "%"])
    ws.append([None, None, "TH", "PR", None])
    ws.append(["RollNo", "STUDENT NAME"])
    if held_row:
        ws.append([None, "Lectures Held", 20, 10, 5])
    ws.append([1, "A STUDENT", values[0][0], 9, 5])
    ws.append([2, "B STUDENT", values[1][0], 2, 1])
    p = tmp_path / "r.xlsx"; wb.save(p)
    return p


def test_counts_mode_with_held_row(tmp_path):
    r = analyse_workbook(make_register(tmp_path))
    a, b = r["students"]
    assert a["subjects"]["DWDM TH"]["pct"] == 75.0 and a["low"] == []
    assert b["risk"] in ("Critical", "At risk")
    assert any("next" in x["text"] for x in b["actions"])


def test_percentage_mode(tmp_path):
    r = analyse_workbook(make_register(tmp_path, held_row=False, values=((90, 0), (50, 0))))
    assert r["students"][0]["subjects"]["DWDM TH"]["pct"] == 90.0


def test_blank_register_is_rejected():
    with pytest.raises(ParseError, match="no marks or attendance"):
        analyse_workbook(SAMPLES.parent / "samples" / "BE_Roll_Attendance_blank_template.xlsx")


def test_filled_sample_and_flat_sample():
    assert analyse_workbook(SAMPLES / "sample_attendance_filled.xlsx")["summary"]["total"] == 71
    flat = analyse_workbook(SAMPLES / "sample_flat_table.xlsx")
    assert flat["format"] == "flat" and flat["students"][0]["previous"] == 70


def test_invalid_inputs(tmp_path):
    bad = tmp_path / "x.xlsx"; bad.write_text("not excel")
    with pytest.raises(ParseError):
        analyse_workbook(bad)
    with pytest.raises(ParseError):
        analyse_workbook(SAMPLES / "sample_flat_table.xlsx", threshold=0)


def test_classes_needed():
    assert classes_needed(15, 20, 75) == 0
    assert classes_needed(10, 20, 75) == 20  # (15-10)/0.25


def test_class_template_columns_and_categories():
    r = analyse_workbook(SAMPLES / "sample_class_data.xlsx")
    by = {s["name"]: s for s in r["students"]}
    assert r["format"] == "flat" and r["summary"]["total"] == 30
    assert by["Rahul"]["internal_pct"] == 90.0 and by["Rahul"]["category"] in ("Excellent", "Good")
    assert by["Kiran"]["category"] == "Needs Support" and by["Kiran"]["support"]
    assert by["Amit"]["category"] in ("Average", "Needs Support") and by["Amit"]["actions"]
    assert sorted(s["rank"] for s in r["students"]) == list(range(1, 31))


def test_out_of_range_values_are_ignored_with_warning(tmp_path):
    wb = Workbook(); ws = wb.active
    ws.append(["Roll No", "Name", "Attendance %", "Internal Marks", "Previous Sem Marks", "Assignment %"])
    ws.append([1, "Over Range", 150, 55, 70, 80])
    p = tmp_path / "o.xlsx"; wb.save(p)
    r = analyse_workbook(p)
    s = r["students"][0]
    assert s["attendance"] is None and s["internal_pct"] is None and len(r["warnings"]) == 2
    assert s["category"] in ("Good", "Average")  # scored on the remaining columns


def test_blank_cells_fall_back_to_rule_based_index(tmp_path):
    wb = Workbook(); ws = wb.active
    ws.append(["Roll No", "Name", "Attendance %", "Internal Marks", "Previous Sem Marks", "Assignment %"])
    ws.append([1, "Partial", 90, None, 80, None])
    p = tmp_path / "p.xlsx"; wb.save(p)
    s = analyse_workbook(p)["students"][0]
    assert s["source"] == "Rule-based index" and s["index"] == round((0.25 * 90 + 0.30 * 80) / 0.55, 1)
