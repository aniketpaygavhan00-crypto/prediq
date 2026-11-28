"""Attendance + performance analysis engine.

Reads an Excel sheet (college attendance register layout, or a flat table),
scores every student and builds a personalised preparation plan.
"""
from __future__ import annotations

import math
import re
from statistics import mean

from openpyxl import load_workbook

SUMMARY_HEADERS = {"total", "%", "percent", "percentage", "remark", "remarks"}
ALIASES = {
    "name": ("student name", "name", "student", "full name"),
    "roll": ("rollno", "roll no", "roll", "roll number", "enrollment no", "enrolment no", "enrollment"),
    "attendance": ("attendance", "attendence", "attendance percentage", "attendance %"),
    "internal": ("internal marks", "internal", "internals", "internal assessment", "ia marks"),
    "previous": ("previous sem marks", "previous sem", "previous marks", "previous semester marks", "prev sem marks",
                 "previous score", "percentage", "marks", "score", "last exam %"),
    "assignment": ("assignment %", "assignment", "assignments", "assignment percentage"),
    "study_hours": ("study hours", "study hour", "study hrs", "hours studied"),
}
WEIGHTS = {"attendance": 0.25, "internal_pct": 0.30, "previous": 0.30, "assignment": 0.15}
CATEGORIES = ["Excellent", "Good", "Average", "Needs Support"]
PARAM_LABELS = {"attendance": "Attendance", "internal_pct": "Internal marks", "previous": "Previous sem marks",
                "assignment": "Assignment"}
SUBJECT_TIPS = [
    (r"dwdm|warehous|mining", "Revise ETL, star/snowflake schemas, OLAP operations and Apriori, decision tree and k-means problems; practise the numericals by hand."),
    (r"pcd|compiler", "Practise lexical analysis, LL(1)/LR parsing tables and intermediate code generation on paper."),
    (r"\bcc\b|cloud", "Revise service/deployment models and virtualization, and do one hands-on lab on a cloud platform."),
    (r"iot|internet of things", "Revise IoT architecture, sensors and protocols (MQTT/CoAP), and be ready to explain one small sensor project."),
    (r"project", "Meet your guide weekly, keep a progress log and finish the next deliverable (synopsis, design or prototype)."),
    (r"seminar", "Finalise your topic, prepare slides and rehearse a 10-minute talk."),
]


class ParseError(ValueError):
    """Raised when the sheet cannot be understood."""


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip().rstrip("%"))
        except ValueError:
            return None
    return None


def _norm(v) -> str:
    return re.sub(r"[^a-z0-9%]+", " ", str(v).lower()).strip() if v is not None else ""


def _is_kind(v) -> bool:
    return isinstance(v, str) and v.strip().upper() in ("TH", "PR")


def _clean_roll(x):
    return int(x) if float(x).is_integer() else x


# ---------------------------------------------------------------- parsing
def _parse_register(rows, default_held, warnings):
    """Register layout: subject row, TH/PR row, then RollNo | Name | columns..."""
    ki = next((i for i, r in enumerate(rows) if sum(map(_is_kind, r)) >= 2), None)
    if not ki:
        return None
    subj_row, kind_row = rows[ki - 1], rows[ki]
    cols, cur = [], None
    for j in range(2, max(len(subj_row), len(kind_row))):
        sv = subj_row[j] if j < len(subj_row) else None
        kv = kind_row[j] if j < len(kind_row) else None
        sname = str(sv).strip() if sv not in (None, "") else None
        if sname:
            if sname.lower() in SUMMARY_HEADERS:
                cur = None
                continue
            cur = sname
        if cur is None:
            continue
        if _is_kind(kv):
            cols.append((j, f"{cur} {kv.strip().upper()}", cur))
        elif sname:
            cols.append((j, cur, cur))
    if not cols:
        return None

    held, people = {}, []
    for r in rows[ki + 1:]:
        roll = _num(r[0]) if r else None
        name = r[1] if len(r) > 1 else None
        if roll is not None and isinstance(name, str) and name.strip():
            people.append((_clean_roll(roll), " ".join(name.split()), r))
        elif re.search(r"held|conducted|total lectures|no\.? of lectures",
                       " ".join(str(x) for x in r[:2] if x).lower()):
            for j, label, _ in cols:
                h = _num(r[j]) if j < len(r) else None
                if h and h > 0:
                    held[label] = h

    students = []
    for roll, name, r in people:
        subs = {}
        for j, label, subject in cols:
            v = _num(r[j]) if j < len(r) else None
            if v is None:
                continue
            h = held.get(label) or default_held
            if h:
                if v > h:
                    warnings.append(f"{name}: {label} attended ({v:g}) exceeds lectures held ({h:g}); capped.")
                att = max(0.0, min(v, h))
                subs[label] = {"pct": round(att / h * 100, 1), "attended": att, "held": h, "subject": subject}
            elif 0 <= v <= 100:
                subs[label] = {"pct": round(v, 1), "attended": None, "held": None, "subject": subject}
            else:
                warnings.append(f"{name}: {label} value {v:g} is not a percentage; ignored. "
                                "Add a 'Lectures Held' row or enter percentages.")
        students.append({"roll": roll, "name": name, "subjects": subs, "internal": None, "previous": None, "assignment": None, "study_hours": None})
    return students, [c[1] for c in cols]


def _parse_flat(rows, warnings, internal_max=40.0):
    idx, start = {}, None
    for i, r in enumerate(rows[:15]):
        found = {}
        for j, v in enumerate(r):
            n = _norm(v)
            for key, names in ALIASES.items():
                if n in names and key not in found:
                    found[key] = j
        if "name" in found and set(found) - {"name", "roll"}:
            idx, start = found, i
            break
    if start is None:
        return None
    limits = {"attendance": 100, "previous": 100, "assignment": 100, "study_hours": 24, "internal": internal_max}
    students = []
    for k, r in enumerate(rows[start + 1:], start=1):
        name = r[idx["name"]] if idx["name"] < len(r) else None
        if not isinstance(name, str) or not name.strip():
            continue
        name = " ".join(name.split())
        vals = {}
        for key, hi in limits.items():
            v = _num(r[idx[key]]) if key in idx and idx[key] < len(r) else None
            if v is not None and not 0 <= v <= hi:
                warnings.append(f"{name}: {key.replace('_', ' ')} value {v:g} is outside 0-{hi:g}; ignored.")
                v = None
            vals[key] = v
        raw = r[idx["roll"]] if "roll" in idx and idx["roll"] < len(r) and r[idx["roll"]] is not None else k
        roll = _clean_roll(raw) if isinstance(raw, (int, float)) else str(raw).strip()
        subs = {}
        if vals["attendance"] is not None:
            subs["Overall attendance"] = {"pct": round(vals["attendance"], 1), "attended": None, "held": None,
                                          "subject": "Overall attendance"}
        students.append({"roll": roll, "name": name, "subjects": subs, "internal": vals["internal"],
                         "internal_max": internal_max, "previous": vals["previous"],
                         "assignment": vals["assignment"], "study_hours": vals["study_hours"]})
    return students, ["Overall attendance"]


# --------------------------------------------------------------- analysis
def classes_needed(attended, held, threshold):
    t = threshold / 100
    return 0 if attended / held >= t else math.ceil((t * held - attended) / (1 - t))


def _risk(overall, low_count, t):
    if overall is None:
        return "No data"
    if overall < t - 15:
        return "Critical"
    if overall < t or low_count >= 2:
        return "At risk"
    if overall < t + 10 or low_count == 1:
        return "Watch"
    return "Good"


def performance_index(st):
    """Weighted 0-100 score over whichever of attendance / internal / previous / assignment are present."""
    avail = {k: st[k] for k in WEIGHTS if st.get(k) is not None}
    if not avail:
        return None
    return round(sum(WEIGHTS[k] * v for k, v in avail.items()) / sum(WEIGHTS[k] for k in avail), 1)


def category_for(index):
    if index is None:
        return "No data"
    return "Excellent" if index >= 85 else "Good" if index >= 70 else "Average" if index >= 50 else "Needs Support"


def _tip(subject):
    for pat, tip in SUBJECT_TIPS:
        if re.search(pat, subject.lower()):
            return tip
    return f"Make a short revision schedule for {subject} and solve previous years' question papers."


def advise(st, t):
    """Return (headline, actions); actions are dicts {when, priority, text}."""
    acts = []

    def add(when, pr, text):
        acts.append({"when": when, "priority": pr, "text": text})

    risk, lows = st["risk"], st["low"]

    def kind(label):
        if label == "Overall attendance":
            return "overall"
        subject = st["subjects"][label]["subject"].lower()
        if re.search(r"project|seminar", subject):
            return "other"
        return "pr" if label.endswith(" PR") else "th"

    def describe(items, limit=5):
        parts = []
        for label, pct in items[:limit]:
            d = st["subjects"][label]
            extra = f", attend next {classes_needed(d['attended'], d['held'], t)} sessions" if d["held"] else ""
            parts.append(f"{label} {pct:.0f}%{extra}")
        more = f" and {len(items) - limit} more" if len(items) > limit else ""
        return "; ".join(parts) + more

    groups = {k: [x for x in lows if kind(x[0]) == k] for k in ("overall", "th", "pr", "other")}
    if groups["overall"]:
        pct = groups["overall"][0][1]
        add("This week", "High", f"Attendance is {pct:.0f}%, {t - pct:.0f} points below the {t:.0f}% requirement. Attend every class from now on and check your attendance weekly.")
        add("Next 2-4 weeks", "Medium", "Collect notes for the classes you missed from a regular classmate and clear doubts with the faculty.")
    if groups["th"]:
        add("This week", "High", f"Theory attendance is below {t:.0f}%: {describe(groups['th'])}. Do not miss any lecture in these subjects.")
        names = ", ".join(dict.fromkeys(st["subjects"][l]["subject"] for l, _ in groups["th"][:5]))
        add("Next 2-4 weeks", "Medium", f"Collect notes for the lectures you missed ({names}) and clear doubts with the faculty.")
    if groups["pr"]:
        add("This week", "High", f"Practical attendance is below {t:.0f}%: {describe(groups['pr'])}.")
        names = ", ".join(dict.fromkeys(st["subjects"][l]["subject"] for l, _ in groups["pr"][:5]))
        add("This week", "High", f"Meet the lab in-charge ({names}) to schedule make-up practicals and get your journal signed.")
    if groups["other"]:
        add("This week", "High", f"Low attendance in {describe(groups['other'])}. Meet your guide/coordinator and agree on what to submit.")

    if risk in ("Critical", "At risk"):
        add("This week", "High", "Meet your class teacher with a recovery plan and ask about the department's make-up / condonation procedure.")
    elif risk == "Watch":
        add("This week", "Medium", "You are close to the limit. Avoid any further absences in the low-attendance subjects.")

    for subject in list(dict.fromkeys(st["subjects"][l]["subject"] for l, _ in groups["th"] + groups["other"]))[:2]:
        add("Next 2-4 weeks", "Medium", f"{subject}: " + _tip(subject))

    h, internal, prev, asg = st["study_hours"], st.get("internal_pct"), st["previous"], st["assignment"]
    if internal is not None and internal < 50:
        add("This week", "High", f"Internal marks are {st['internal']:g}/{st['internal_max']:g} ({internal:.0f}%). Meet the faculty, list the topics where marks were lost and re-attempt those questions.")
    elif internal is not None and internal < 70:
        add("Next 2-4 weeks", "Medium", f"Internal marks are {internal:.0f}%. Solve past internal papers and aim for 70% or more in the next test.")
    if asg is not None and asg < 60:
        add("This week", "High", f"Assignment score is {asg:.0f}%. Submit pending work first, then keep a weekly checklist so nothing is missed.")
    elif asg is not None and asg < 80:
        add("Next 2-4 weeks", "Medium", f"Assignment score is {asg:.0f}%. Start earlier and ask for feedback before the final submission.")
    if prev is not None and prev < 50:
        add("Next 2-4 weeks", "High", f"Previous semester marks ({prev:.0f}%) suggest weak foundations. Revisit core prerequisite topics in 30-minute daily blocks.")
    elif prev is not None and prev < 65:
        add("Next 2-4 weeks", "Medium", f"Previous semester marks ({prev:.0f}%) leave room to grow. Strengthen the subjects where you scored lowest.")
    if st.get("category") == "Excellent":
        add("Before exams", "Low", "Strong overall performance. Stretch yourself with advanced problems, a project or a certification, and mentor classmates.")
    if h is not None:
        if h < 2:
            add("This week", "High", f"You study about {h:g} h/day. Build up to 2-3 focused hours using fixed daily slots.")
        elif h > 8:
            add("This week", "Low", f"You study about {h:g} h/day. Protect sleep and add short breaks so the time stays productive.")

    if risk != "Good":
        add("Before exams", "Medium", f"Keep attendance at {min(t + 5, 100):.0f}% or more as a buffer, make a full revision timetable and finish the last 3 years' papers.")
    else:
        add("Before exams", "Low", "Keep attendance steady and start revision early. Helping classmates is a good way to reinforce your own learning.")

    headline = {
        "Excellent": "Excellent performance. Keep up the consistency.",
        "Good": "Good performance with clear room to improve.",
        "Average": "Average performance. Targeted effort can lift it quickly.",
        "Needs Support": "May benefit from additional academic support.",
        "No data": "No data found for this student.",
    }[st.get("category", "No data")]
    if risk in ("Critical", "At risk"):
        headline += " Attendance needs urgent attention."
    when_order = {"This week": 0, "Next 2-4 weeks": 1, "Before exams": 2}
    prio_order = {"High": 0, "Medium": 1, "Low": 2}
    acts.sort(key=lambda a: (when_order[a["when"]], prio_order[a["priority"]]))
    return headline, acts


def analyse_student(st, t):
    subs = st["subjects"]
    if subs:
        if all(d["held"] for d in subs.values()):
            overall = sum(d["attended"] for d in subs.values()) / sum(d["held"] for d in subs.values()) * 100
        else:
            overall = mean(d["pct"] for d in subs.values())
    else:
        overall = None
    st["overall"] = None if overall is None else round(overall, 1)
    st["low"] = sorted(((k, d["pct"]) for k, d in subs.items() if d["pct"] < t), key=lambda x: x[1])
    st["risk"] = _risk(overall, len(st["low"]), t)
    st["attendance"] = st["overall"]
    st["internal_pct"] = (round(st["internal"] / st["internal_max"] * 100, 1)
                          if st.get("internal") is not None and st.get("internal_max") else None)
    return st


def _fmt(st, key):
    v = st.get(key)
    if v is None:
        return "-"
    return f"{st['internal']:g}/{st['internal_max']:g}" if key == "internal_pct" else f"{v:.0f}%"


def analyse_workbook(path, threshold: float = 75.0, default_held: float | None = None,
                     internal_max: float = 40.0) -> dict:
    """path may be a file path or a file-like object."""
    import ml  # local import keeps scikit-learn optional

    if not 1 <= threshold <= 100:
        raise ParseError("Attendance threshold must be between 1 and 100.")
    if default_held is not None and default_held <= 0:
        raise ParseError("Lectures held must be a positive number.")
    if internal_max <= 0:
        raise ParseError("Internal marks maximum must be a positive number.")
    try:
        wb = load_workbook(path, data_only=True)
    except Exception as exc:
        raise ParseError("Could not open the file. Please upload a valid .xlsx workbook.") from exc

    warnings, parsed, fmt = [], None, None
    for ws in wb.worksheets:
        rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
        for name in ("flat", "register"):
            parsed = (_parse_flat(rows, warnings, internal_max) if name == "flat"
                      else _parse_register(rows, default_held, warnings))
            if parsed and parsed[0]:
                fmt = name
                break
        if fmt:
            break
    if not fmt:
        raise ParseError("No student rows found. Use the template (Roll No, Name, Attendance %, Internal Marks, "
                         "Previous Sem Marks, Assignment %) or the attendance-register layout.")

    students, labels = parsed
    students = [analyse_student(s, threshold) for s in students]

    # 1) rule-based index for everyone, 2) ML prediction where all four features exist
    for s in students:
        s["index"] = performance_index(s)
        s.update(category=category_for(s["index"]), source="Rule-based index", confidence=None, probs=None)
    full = [s for s in students if all(s.get(k) is not None for k in ml.FEATURES)]
    for s, (cat, probs) in zip(full, ml.predict([[s[k] for k in ml.FEATURES] for s in full]) or []):
        s.update(category=cat, source="ML model (Random Forest)", confidence=round(max(probs.values()) * 100),
                 probs={k: round(v * 100) for k, v in sorted(probs.items(), key=lambda kv: -kv[1])})

    scored = [s for s in students if s["index"] is not None]
    if not scored:
        raise ParseError("Students were found but no marks or attendance values are filled in yet.")

    param_avgs = {PARAM_LABELS[k]: round(mean(v), 1) for k in PARAM_LABELS
                  if (v := [s[k] for s in students if s.get(k) is not None])}
    for rank, s in enumerate(sorted(scored, key=lambda x: -x["index"]), 1):
        s["rank"] = rank
    for s in students:
        s.setdefault("rank", None)
        s["support"] = s["category"] == "Needs Support" or s["risk"] in ("Critical", "At risk")
        s["params"] = [{"label": PARAM_LABELS[k], "text": _fmt(s, k), "value": s[k],
                        "avg": param_avgs.get(PARAM_LABELS[k])} for k in PARAM_LABELS if s.get(k) is not None]
        strong = [p["label"] for p in s["params"] if p["value"] >= 75]
        weak = [p["label"] for p in s["params"] if p["value"] < 60]
        first = s["name"].split()[0].title()
        s["analysis"] = (f"{first} is in the {s['category']} band with a performance index of {s['index']} "
                         f"(rank {s['rank']} of {len(scored)}). " if s["index"] is not None else "") + \
            (f"Strengths: {', '.join(strong)}. " if strong else "") + (f"Needs work: {', '.join(weak)}." if weak else "")
        s["headline"], s["actions"] = advise(s, threshold)

    sub_avgs = {l: round(mean(s["subjects"][l]["pct"] for s in students if l in s["subjects"]), 1)
                for l in labels if any(l in s["subjects"] for s in students)}
    hist = [0] * 10
    for s in scored:
        hist[min(int(s["index"] // 10), 9)] += 1
    return {
        "format": fmt, "threshold": threshold, "labels": list(sub_avgs), "warnings": warnings[:25],
        "students": students,
        "summary": {
            "total": len(students), "support": sum(s["support"] for s in students),
            "cats": {k: sum(s["category"] == k for s in students) for k in (*CATEGORIES, "No data")},
            "risks": {k: sum(s["risk"] == k for s in students) for k in ("Critical", "At risk", "Watch", "Good", "No data")},
            "class_avg": round(mean(s["index"] for s in scored), 1), "param_avgs": param_avgs,
            "subject_avgs": sub_avgs, "hist": hist, "used_ml": bool(full),
            "weakest": min(sub_avgs, key=sub_avgs.get) if sub_avgs else None,
        },
    }
