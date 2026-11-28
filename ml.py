"""Machine-learning layer (scikit-learn Random Forest).

The model is trained from data/training_data.csv the first time it is needed (takes ~1 s) and cached in
model/. If scikit-learn is missing or training fails, the app silently falls back to the rule-based index.
"""
from __future__ import annotations

import csv
import logging
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "training_data.csv"
MODEL_PATH = ROOT / "model" / "performance_model.joblib"
FEATURES = ["attendance", "internal_pct", "previous", "assignment"]
log = logging.getLogger(__name__)
_model, _tried = None, False


def train(path: Path = DATA_PATH, save: bool = True):
    """Train on a CSV with columns attendance, internal_pct, previous, assignment, category. Returns (model, accuracy)."""
    import joblib
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import train_test_split

    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if len(rows) < 40:
        raise ValueError("Need at least 40 labelled rows to train.")
    X = [[float(r[c]) for c in FEATURES] for r in rows]
    y = [r["category"] for r in rows]
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    model = RandomForestClassifier(n_estimators=200, min_samples_leaf=2, random_state=42).fit(X_tr, y_tr)
    accuracy = model.score(X_te, y_te)
    model.fit(X, y)  # final model uses all rows
    if save:
        try:
            MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
            joblib.dump(model, MODEL_PATH)
        except OSError:  # read-only filesystem (e.g. Vercel): keep the model in memory only
            log.info("Could not cache the model on disk; it stays in memory.")
    return model, accuracy


def get_model():
    global _model, _tried
    if not _tried:
        _tried = True
        try:
            import joblib
            try:
                _model = joblib.load(MODEL_PATH)
            except Exception:  # missing file or different scikit-learn version: retrain locally
                _model = train()[0]
        except Exception as exc:
            log.warning("ML model unavailable (%s); using rule-based index.", exc)
    return _model


def predict(rows):
    """rows: list of [attendance, internal_pct, previous, assignment] -> list of (category, {category: prob}) or None."""
    model = get_model()
    if model is None or not rows:
        return None
    return [(str(model.classes_[p.argmax()]), {str(c): float(v) for c, v in zip(model.classes_, p)})
            for p in model.predict_proba(rows)]
