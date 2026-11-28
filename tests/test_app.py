import io
import sys
from pathlib import Path

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def _post(client, fileobj, name="a.xlsx"):
    return client.post("/analyze", data={"sheet": (fileobj, name)}, content_type="multipart/form-data")


def test_upload_flow_all_pages():
    c = app.test_client()
    r = _post(c, open(SAMPLES / "sample_attendance_filled.xlsx", "rb"))
    assert r.status_code == 302
    base = r.headers["Location"]
    for suffix in ("", "/student/3401", "/print", "/report.xlsx"):
        assert c.get(base + suffix).status_code == 200


def test_student_without_data_does_not_crash_results():
    wb = Workbook(); ws = wb.active
    ws.append(["Student Name", "Roll No", "Attendance"])
    ws.append(["Ravi", 1, 80]); ws.append(["Neha", 2, None]); ws.append(["Amit", 3, 40])
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    c = app.test_client()
    r = _post(c, buf)
    assert r.status_code == 302 and c.get(r.headers["Location"]).status_code == 200


def test_bad_uploads_give_friendly_errors():
    c = app.test_client()
    assert _post(c, io.BytesIO(b"junk")).status_code == 400
    assert _post(c, io.BytesIO(b"x"), "a.csv").status_code == 400


def test_exports_find_and_pdf():
    c = app.test_client()
    base = _post(c, open(SAMPLES / "sample_class_data.xlsx", "rb")).headers["Location"]
    assert c.get(base + "/student/101").status_code == 200
    assert c.get(base + "/find?roll=103").status_code == 302
    assert "missing=999" in c.get(base + "/find?roll=999").headers["Location"]
    for suffix in ("/student/101/pdf", "/class.pdf", "/all.pdf"):
        r = c.get(base + suffix)
        assert r.status_code == 200 and r.data.startswith(b"%PDF")
    assert c.get("/template.xlsx").status_code == 200
    assert c.get(base + "/student/999/pdf").status_code == 404


def test_branding_assets_are_wired_in():
    c = app.test_client()
    html = c.get("/").get_data(as_text=True)
    assert "PREDIQ" in html and "prediq-icon.svg" in html and "favicon.svg" in html and "AuraEd" not in html
    for f in ("prediq-icon.svg", "favicon.svg", "favicon.ico", "prediq-icon-192.png", "style.css", "prediq-logo-pdf.png"):
        assert c.get(f"/static/{f}").status_code == 200, f
