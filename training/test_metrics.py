"""Measure accuracy, precision, recall and F1 of the QR-Sim model on the TEST window (days 81-89).

Usage (from the project root, after generating the raw data):
    .venv\\Scripts\\python.exe training\\generate_qrsim_dz.py --out <folder>\\qrsim_dz_raw.parquet
    .venv\\Scripts\\python.exe training\\test_metrics.py --raw <folder>\\qrsim_dz_raw.parquet

A payment counts as POSITIVE (flagged) when the app would send it to REVIEW or BLOCK, i.e. score >= review_from.
A second line uses BLOCK only (score >= block_from). The thresholds come from model/qrsim_xgb_meta.json,
which the existing evaluation already checked against validation data.
This script only prints. It does not write to reports/.

SYNTHETIC data only (QR-Sim DZ). The numbers measure how well the model learns the generator's rules.
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd
import xgboost as xgb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "training"))
from features_qrsim import build  # noqa: E402


def binary_metrics(y, flagged):
    """Confusion-matrix counts and the four metrics. Positive = fraud, predicted positive = flagged."""
    tp = int(np.sum(flagged & (y == 1)))
    fp = int(np.sum(flagged & (y == 0)))
    fn = int(np.sum(~flagged & (y == 1)))
    tn = int(np.sum(~flagged & (y == 0)))
    n = tp + fp + fn + tn
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    accuracy = (tp + tn) / n if n else 0.0
    return {"TP": tp, "FP": fp, "FN": fn, "TN": tn, "accuracy": accuracy,
            "precision": precision, "recall": recall, "f1": f1}


def show(title, m):
    print(f"\n{title}")
    print(f"  accuracy   {m['accuracy']:.4f}")
    print(f"  precision  {m['precision']:.4f}")
    print(f"  recall     {m['recall']:.4f}")
    print(f"  F1         {m['f1']:.4f}")
    print(f"  confusion  TP={m['TP']}  FP={m['FP']}  FN={m['FN']}  TN={m['TN']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True, help="qrsim_dz_raw.parquet from training/generate_qrsim_dz.py")
    ap.add_argument("--model", default=os.path.join(ROOT, "model", "qrsim_xgb.json"))
    ap.add_argument("--meta", default=os.path.join(ROOT, "model", "qrsim_xgb_meta.json"))
    args = ap.parse_args()

    with open(args.meta, encoding="utf-8") as f:
        meta = json.load(f)
    feats = meta["features"]
    review_from = meta["policy"]["review_from"]
    block_from = meta["policy"]["block_from"]

    raw = pd.read_parquet(args.raw)
    day = raw.t.values // 86400
    tr_raw = raw[day <= 62]
    cat_med = tr_raw[tr_raw.isFraud == 0].groupby("category").amount.median().to_dict()
    df, X, _ = build(raw, cat_med)
    y = df.isFraud.values
    d = df.t.values // 86400
    te = d >= 81

    booster = xgb.Booster()
    booster.load_model(args.model)
    # same restriction as training/evaluate_qrsim.py: keep best_iteration + 1 trees
    scores = booster.predict(xgb.DMatrix(X[feats].values, feature_names=feats),
                             iteration_range=(0, int(meta["best_iteration"]) + 1))

    yt, st = y[te], scores[te]
    print(f"Test window (days 81-89): {len(yt)} payments, {int(yt.sum())} fraud "
          f"({yt.mean():.4%} fraud rate as generated)")
    print(f"Thresholds from metadata: review_from={review_from:.6f}, block_from={block_from:.6f}")

    show("FLAGGED = REVIEW or BLOCK (score >= review_from)", binary_metrics(yt, st >= review_from))
    show("FLAGGED = BLOCK only (score >= block_from)", binary_metrics(yt, st >= block_from))
    print("\nSYNTHETIC data. Test-window fraud rate is as generated, not a real-world rate.")


if __name__ == "__main__":
    main()
