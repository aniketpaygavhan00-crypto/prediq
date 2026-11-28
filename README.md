# PREDIQ: Student Performance Prediction (Excel + Machine Learning)

A teacher uploads **one Excel sheet**. The system analyses every student, predicts a performance
category with a **scikit-learn Random Forest**, flags students who may need support, and produces
individual and class reports (web, Excel and PDF).

## Run
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py          # open http://127.0.0.1:7860
```
Try `samples/sample_class_data.xlsx`. The ML model trains itself on first run (about 1 second).

## Deploy with Docker / VPS
On a Docker-enabled server:

```bash
docker compose up -d --build
```

The app is available on port `7860` (or set `PORT=8080` before starting). Uploaded analysis results are
kept in a persistent Docker volume at `/data/student-analyzer` and expire after 2 hours.

## Excel format (download the template from the upload page)
| Roll No | Name | Attendance % | Internal Marks | Previous Sem Marks | Assignment % |
|---|---|---|---|---|---|
| 101 | Rahul | 85 | 36 | 78 | 90 |

Attendance, previous marks and assignment are out of 100. Internal marks are out of 40 (changeable on the
upload page). Blank cells are allowed; out-of-range values are ignored with a warning. A college
attendance-register layout (subject TH/PR columns, optional `Lectures Held` row) is also supported.

## What you get
* **Individual analysis**: pick a roll number to see parameters vs class average, predicted category,
  model confidence, a written analysis and a personalised plan (this week / next 2-4 weeks / before exams). PDF download.
* **Overall analysis**: category donut, parameter averages, score distribution, top performers,
  students needing attention and a searchable table. Class PDF, all-students PDF and an Excel report
  (class summary + action plans).

## How prediction works
1. **Performance index** (0-100) = attendance 25% + internal 30% + previous sem 30% + assignment 15%
   (re-weighted if a column is blank).
2. **Category**: Excellent >= 85, Good >= 70, Average >= 50, Needs Support < 50.
3. When all four columns exist, the **Random Forest** predicts the category and its confidence;
   otherwise the index decides. "May need support" = category Needs Support, or attendance Critical / At risk.

> **Important:** `data/training_data.csv` is **synthetic demo data**. For real use, replace it with your
> past students (columns `attendance, internal_pct, previous, assignment, category`) and run `python train.py`,
> which prints hold-out accuracy. Treat predictions as decision support for teachers, not a verdict on a student.

## Project layout
`app.py` Flask routes | `analyzer.py` parsing, index, plans | `ml.py` + `train.py` model |
`report.py` Excel | `pdf_report.py` PDF | `templates/`, `static/` UI | `tests/` | `samples/`

Uploaded data is stored as temporary JSON and deleted after 2 hours. This is student data: if you host
it online, put it behind your college login. Tests: `pip install pytest && pytest`.

## Deploy on Vercel
1. Push this folder to a GitHub repository (the folder with `app.py` must be the repo root).
2. Vercel dashboard > **Add New > Project** > import the repo > **Deploy** (Flask is detected automatically).
3. In the project open **Storage**, add an **Upstash Redis** store from the Marketplace and connect it to the project.
   Vercel injects `KV_REST_API_URL` and `KV_REST_API_TOKEN` (or `UPSTASH_REDIS_REST_*`); `store.py` reads either.
4. **Redeploy** so the variables take effect. Without Redis, results are kept in `/tmp`, which is not shared between
   serverless instances, so pages may report "analysis expired".

CLI alternative: `npm i -g vercel`, then `vercel` (preview) and `vercel --prod` (live).

Notes: request bodies are limited to 4.5 MB (the app caps uploads at 4 MB); the ML model trains in memory on a cold
start (1-2 s) because the disk is read-only; `public/static/style.css` is the copy Vercel serves, so keep it in sync
with `static/style.css` if you edit the styles. **Your deployment URL is public by default**: protect it
(Vercel Deployment Protection, or add a login) because it handles student data.

## Interface
Full-screen dashboard layout with a sidebar (New analysis, Overview, Students, exports). The PREDIQ mark (graduation cap with a rising arrow) lives in `static/prediq-icon.svg`; the favicon and PDF header logo are in `static/` too. Keep `public/static/` in sync for Vercel.
