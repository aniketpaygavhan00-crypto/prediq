"""Train (or retrain) the performance model.

    python train.py              # trains on data/training_data.csv (creates synthetic demo data if missing)

To use real data, replace data/training_data.csv with past students: columns
attendance, internal_pct, previous, assignment (all 0-100) and category
(Excellent / Good / Average / Needs Support), then run this script again.
"""
import csv
import random

import ml
from analyzer import category_for, performance_index


def generate_synthetic(path=ml.DATA_PATH, n=600, seed=42):
    rnd = random.Random(seed)
    clip = lambda v: max(0.0, min(100.0, v))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([*ml.FEATURES, "category"])
        for _ in range(n):
            ability = rnd.uniform(25, 97)
            row = {k: round(clip(rnd.gauss(ability, 9)), 1) for k in ml.FEATURES}
            label = category_for(performance_index(row) + rnd.gauss(0, 3))
            w.writerow([*(row[k] for k in ml.FEATURES), label])


if __name__ == "__main__":
    if not ml.DATA_PATH.exists():
        generate_synthetic()
        print("Created SYNTHETIC demo data - replace it with real historical results for real use.")
    model, acc = ml.train()
    print(f"Model saved to {ml.MODEL_PATH.name}. Hold-out accuracy: {acc:.0%}")
