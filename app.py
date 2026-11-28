"""Flask app: upload an Excel sheet, get per-student analysis and preparation plans."""
from __future__ import annotations

import logging
import os
import re
import uuid
from io import BytesIO
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, send_file, url_for

import store
from analyzer import ParseError, analyse_workbook
from pdf_report import build_pdf
from report import build_report, build_template

ID_RE = re.compile(r"^[0-9a-f]{32}$")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024  # Vercel rejects request bodies above 4.5 MB


def _load(rid):
    if not ID_RE.match(rid):
        abort(404)
    try:
        data = store.load(rid)
    except Exception:
        app.logger.exception("Result storage failed")
        abort(503, "Result storage is unavailable. Check the Redis settings and try again.")
    if data is None:
        abort(404, "This analysis has expired. Please upload the sheet again.")
    return data


@app.get("/")
def index():
    return render_template("index.html", error=None)


@app.post("/analyze")
def analyze():
    f = request.files.get("sheet")
    try:
        if not f or not f.filename:
            raise ParseError("Choose an Excel (.xlsx) file first.")
        if not f.filename.lower().endswith((".xlsx", ".xlsm")):
            raise ParseError("Only .xlsx files are supported. In Excel use File > Save As > .xlsx.")
        try:
            threshold = float(request.form.get("threshold") or 75)
            held = float(request.form["held"]) if request.form.get("held") else None
            internal_max = float(request.form.get("internal_max") or 40)
        except ValueError:
            raise ParseError("Threshold, lectures held and internal marks maximum must be numbers.")
        # Read into memory: no temp file, so it also works on Windows.
        result = analyse_workbook(BytesIO(f.read()), threshold, held, internal_max)
    except ParseError as exc:
        return render_template("index.html", error=str(exc)), 400
    except Exception:
        app.logger.exception("Unexpected error while analysing upload")
        return render_template("index.html", error="Something went wrong while reading that file. "
                               "Check that it is a normal .xlsx workbook and try again."), 500

    rid = uuid.uuid4().hex
    try:
        store.save(rid, result)
    except Exception:
        app.logger.exception("Could not save results")
        return render_template("index.html", error="Could not store the results. If this is hosted on Vercel, "
                               "connect an Upstash Redis store to the project and redeploy."), 503
    return redirect(url_for("results", rid=rid))


CAT_COLORS = {"Excellent": "#10b981", "Good": "#3b82f6", "Average": "#eab308", "Needs Support": "#ef4444", "No data": "#94a3b8"}


@app.get("/template.xlsx")
def template():
    return send_file(build_template(), as_attachment=True, download_name="Student_Data_Template.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/r/<rid>")
def results(rid):
    r = _load(rid)
    st = r["students"]
    ranked = sorted(st, key=lambda s: (s["index"] is None, s["index"] or 0))
    scored = [s for s in st if s["index"] is not None]
    total, acc, stops = r["summary"]["total"] or 1, 0.0, []
    for k, c in CAT_COLORS.items():
        n = r["summary"]["cats"][k]
        if n:
            stops.append(f"{c} {acc:.2f}% {acc + n / total * 100:.2f}%")
            acc += n / total * 100
    return render_template("results.html", r=r, rid=rid, ranked=ranked, donut=", ".join(stops),
                           top=sorted(scored, key=lambda s: -s["index"])[:5],
                           needs=[s for s in ranked if s["support"]][:5], hist_max=max(r["summary"]["hist"]) or 1,
                           missing=request.args.get("missing"))


@app.get("/r/<rid>/find")
def find(rid):
    roll = request.args.get("roll", "").strip()
    r = _load(rid)
    if any(str(s["roll"]) == roll for s in r["students"]):
        return redirect(url_for("student", rid=rid, roll=roll))
    return redirect(url_for("results", rid=rid, missing=roll[:20]))


def _pdf(buf, name):
    return send_file(buf, as_attachment=True, download_name=name, mimetype="application/pdf")


@app.get("/r/<rid>/student/<roll>/pdf")
def student_pdf(rid, roll):
    r = _load(rid)
    s = next((x for x in r["students"] if str(x["roll"]) == roll), None)
    if s is None:
        abort(404)
    return _pdf(build_pdf(r, [s]), f"report_{roll}.pdf")


@app.get("/r/<rid>/class.pdf")
def class_pdf(rid):
    return _pdf(build_pdf(_load(rid), include_class=True), "class_report.pdf")


@app.get("/r/<rid>/all.pdf")
def all_pdf(rid):
    r = _load(rid)
    return _pdf(build_pdf(r, r["students"], include_class=True), "all_student_reports.pdf")


@app.get("/r/<rid>/student/<roll>")
def student(rid, roll):
    r = _load(rid)
    s = next((x for x in r["students"] if str(x["roll"]) == roll), None)
    if s is None:
        abort(404)
    return render_template("student.html", r=r, s=s, rid=rid, cat_colors=CAT_COLORS)


@app.get("/r/<rid>/print")
def print_all(rid):
    return render_template("print.html", r=_load(rid), rid=rid)


@app.get("/r/<rid>/report.xlsx")
def download(rid):
    return send_file(build_report(_load(rid)), as_attachment=True, download_name="student_analysis.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.errorhandler(404)
def not_found(e):
    return render_template("index.html", error=getattr(e, "description", "Page not found.")), 404


@app.errorhandler(500)
def server_error(e):
    return render_template("index.html", error="Unexpected server error. Please try again."), 500


@app.errorhandler(413)
def too_big(e):
    return render_template("index.html", error="File is too large (limit 4 MB)."), 413


logging.basicConfig(level=logging.INFO)

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "7860")), debug=False)
