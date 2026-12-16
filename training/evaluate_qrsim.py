"""Evaluate the QR-Sim model and produce the C1 reports (reports/qrsim/).

Usage (from the project root, after generating the data with training/generate_qrsim_dz.py):
    .venv\\Scripts\\python.exe training\\evaluate_qrsim.py --raw path\\to\\qrsim_dz_raw.parquet

What it checks and writes
    1. Rebuilds the 24 training features from the raw data (training/features_qrsim.py).
    2. Confirms the thresholds in model/qrsim_xgb_meta.json were chosen on VALIDATION (days 63-80),
       by recomputing them from the validation scores and comparing.
    3. Scores the TEST window (days 81-89) once, with xgboost, and confirms that the pure-Python scorer
       used by the app (qtrust/xgb.py) gives the same scores on a sample.
    4. Writes reports/qrsim/evaluation.json, the C1 decision table, the trade-off table and two charts.

C1 counts are kept apart on purpose:
    flagged    = the system sent the payment to REVIEW or BLOCK (a candidate, not a finding)
    confirmed  = flagged AND a human disposition says fraud (only with a labelled test or an analyst)
    false alarm= flagged AND the payment is legitimate
Dispositions here are SIMULATED from the known labels with an assumed analyst accuracy. They are labelled
"simulated" in every output and must not be read as real analyst work.

SYNTHETIC data only. Results measure how well the model learns the generator's rules.
"""
import argparse
import json
import os
import sys
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "training"))
from features_qrsim import build  # noqa: E402
from qtrust.xgb import XGBTreeModel  # noqa: E402

SIMULATED_ANALYST_ACCURACY = 0.90  # assumption for the simulated dispositions; not a measured value
RNG_SEED = 7


def best_f1_threshold(y, p):
    P, R, T = precision_recall_curve(y, p)
    f1 = 2 * P * R / np.maximum(P + R, 1e-12)
    return float(T[int(np.nanargmax(f1[:-1]))])


def realistic(y, p, thr, rate=0.005, reps=50):
    """Keep every legitimate test row and sample frauds so they are `rate` of the set. Averaged over draws."""
    rng = np.random.default_rng(RNG_SEED)
    norm, fr = np.flatnonzero(y == 0), np.flatnonzero(y == 1)
    k = max(1, int(round(rate / (1 - rate) * len(norm))))
    rows = []
    for _ in range(reps):
        idx = np.r_[norm, rng.choice(fr, k, replace=False)]
        rows.append(metrics(y[idx], p[idx] >= thr, p[idx]))
    return {kk: float(np.mean([r[kk] for r in rows])) for kk in rows[0]}


def metrics(y, pred, p):
    return dict(precision=float(precision_score(y, pred, zero_division=0)), recall=float(recall_score(y, pred)),
                f1=float(f1_score(y, pred)), AP=float(average_precision_score(y, p)),
                ROC_AUC=float(roc_auc_score(y, p)), accuracy=float((pred == y).mean()))


def c1_table(y, p, t_review_from, t_block_from, mask_label):
    """APPROVE / REVIEW / BLOCK counts on a window, with fraud and false-alarm counts kept apart."""
    dec = np.where(p >= t_block_from, "BLOCK", np.where(p >= t_review_from, "REVIEW", "APPROVE"))
    rows = []
    for d in ("APPROVE", "REVIEW", "BLOCK"):
        sel = dec == d
        rows.append(dict(window=mask_label, decision=d, payments=int(sel.sum()),
                         share_of_payments=float(sel.mean()), fraud=int(y[sel].sum()),
                         legitimate=int((y[sel] == 0).sum()),
                         precision=float(y[sel].mean()) if sel.any() else 0.0))
    flagged = dec != "APPROVE"
    rows.append(dict(window=mask_label, decision="FLAGGED (REVIEW+BLOCK)", payments=int(flagged.sum()),
                     share_of_payments=float(flagged.mean()), fraud=int(y[flagged].sum()),
                     legitimate=int((y[flagged] == 0).sum()),
                     precision=float(y[flagged].mean()) if flagged.any() else 0.0))
    rows.append(dict(window=mask_label, decision="MISSED FRAUD (APPROVE, fraud)", payments=int(y[~flagged].sum()),
                     share_of_payments=float(y[~flagged].sum() / max(y.sum(), 1)), fraud=int(y[~flagged].sum()),
                     legitimate=0, precision=0.0))
    return rows


def simulated_dispositions(y, flagged_mask, seed=RNG_SEED):
    """SIMULATED analyst outcomes for flagged payments: the analyst is right with SIMULATED_ANALYST_ACCURACY."""
    rng = np.random.default_rng(seed)
    idx = np.flatnonzero(flagged_mask)
    right = rng.random(len(idx)) < SIMULATED_ANALYST_ACCURACY
    marks_fraud = np.where(right, y[idx] == 1, y[idx] == 0)  # analyst's simulated verdict
    truly_fraud = y[idx] == 1
    return {
        "simulated": True,
        "analyst_accuracy_assumed": SIMULATED_ANALYST_ACCURACY,
        "flagged_for_review_or_block": int(len(idx)),
        "analyst_marks_fraud": int(marks_fraud.sum()),
        "of_which_truly_fraud": int((marks_fraud & truly_fraud).sum()),
        "analyst_marks_legitimate": int((~marks_fraud).sum()),
        "of_which_truly_legitimate": int((~marks_fraud & ~truly_fraud).sum()),
        "note": "Simulated outcomes from known labels. Not real analyst work. A flag is not a confirmed fraud.",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True, help="qrsim_dz_raw.parquet from training/generate_qrsim_dz.py")
    ap.add_argument("--model", default=os.path.join(ROOT, "model", "qrsim_xgb.json"))
    ap.add_argument("--meta", default=os.path.join(ROOT, "model", "qrsim_xgb_meta.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "reports", "qrsim"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    t0 = time.time()
    meta = json.load(open(args.meta, encoding="utf-8"))
    raw = pd.read_parquet(args.raw)
    day = raw.t.values // 86400
    tr_raw = raw[day <= 62]
    cat_med = tr_raw[tr_raw.isFraud == 0].groupby("category").amount.median().to_dict()
    df, X, _ = build(raw, cat_med)
    feats = meta["features"]
    y = df.isFraud.values
    d = df.t.values // 86400
    tr, va, te = d <= 62, (d >= 63) & (d <= 80), d >= 81

    booster = xgb.Booster()
    booster.load_model(args.model)
    # early stopping kept best_iteration + 1 trees; the file holds more, so restrict the prediction like sklearn does
    pv_all = booster.predict(xgb.DMatrix(X[feats].values, feature_names=feats),
                             iteration_range=(0, int(meta["best_iteration"]) + 1))

    # 1) thresholds from validation only
    pv = pv_all[va]
    thr_review_best_f1 = best_f1_threshold(y[va], pv)
    t_review_from_check = min(float(np.quantile(pv, 0.90)), thr_review_best_f1 * 0.5)
    ok_block = abs(thr_review_best_f1 - meta["policy"]["block_from"]) < 1e-6
    ok_review = abs(t_review_from_check - meta["policy"]["review_from"]) < 1e-6
    if not (ok_block and ok_review):
        raise SystemExit("Thresholds in the metadata do not match a validation-only recomputation.")

    # 2) test window, scored once
    pt = pv_all[te]
    yt = y[te]
    block_from, review_from = meta["policy"]["block_from"], meta["policy"]["review_from"]

    # 3) serving scorer parity on a sample (pure-Python walker used by the app)
    walker = XGBTreeModel(args.model, args.meta)
    rng = np.random.default_rng(RNG_SEED)
    sample = rng.choice(np.flatnonzero(te), size=min(500, int(te.sum())), replace=False)
    max_gap = 0.0
    for i in sample:
        x = X.iloc[i][feats].tolist()
        s = 1.0 / (1.0 + np.exp(-walker.margin(x)))
        max_gap = max(max_gap, abs(s - pt[np.searchsorted(np.flatnonzero(te), i)]))
    parity = {"sample": int(len(sample)), "max_abs_score_difference": float(max_gap)}

    result = {
        "data": {"rows": int(len(df)), "frauds": int(y.sum()), "status": "SYNTHETIC (QR-Sim DZ)"},
        "split": meta["split"],
        "thresholds_recomputed_from_validation": {"review_from": t_review_from_check,
                                                  "block_from": thr_review_best_f1},
        "scorer_parity_vs_xgboost": parity,
        "metrics": {
            "validation": metrics(y[va], pv >= thr_review_best_f1, pv),
            "test_fraud_rate_as_generated": metrics(yt, pt >= block_from, pt),
            "test_fraud_rate_0.5pct_realistic": realistic(yt, pt, block_from),
        },
        "c1_decisions_test": c1_table(yt, pt, review_from, block_from, "test (days 81-89)"),
        "c1_decisions_validation": c1_table(y[va], pv, review_from, block_from, "validation (days 63-80)"),
    }
    flagged_test = pt >= review_from
    result["simulated_dispositions_test"] = simulated_dispositions(yt, flagged_test)

    # 4) trade-off table: thresholds grid, chosen on validation, reported on test
    rows = []
    for q in (0.90, 0.95, 0.97, 0.98, 0.99, 0.995):
        thr = float(np.quantile(pv, q))
        for name, yy, ss in (("validation", y[va], pv), ("test", yt, pt)):
            pred = ss >= thr
            rows.append(dict(threshold=thr, flagged_share_target=round(1 - q, 4), window=name,
                             precision=float(precision_score(yy, pred, zero_division=0)),
                             recall=float(recall_score(yy, pred)), flagged_share=float(pred.mean())))
    pd.DataFrame(rows).to_csv(os.path.join(args.out, "tradeoff_thresholds.csv"), index=False)

    # 5) charts
    pr_p, pr_r, _ = precision_recall_curve(yt, pt)
    fig, ax = plt.subplots(figsize=(6, 4.5))
    ax.plot(pr_r, pr_p, color="#4F7CFF", lw=2)
    ax.set_xlabel("Recall (share of frauds caught)"); ax.set_ylabel("Precision")
    ax.set_title("Precision-recall, test window (QR-Sim DZ, synthetic)"); ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(os.path.join(args.out, "pr_curve_test.png"), dpi=130); plt.close(fig)
    cm = confusion_matrix(yt, pt >= block_from)
    fig, ax = plt.subplots(figsize=(4.5, 4))
    ax.imshow(cm, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["Not flagged", "Flagged"])
    ax.set_yticks([0, 1]); ax.set_yticklabels(["Legitimate", "Fraud"])
    ax.set_xlabel("System decision"); ax.set_ylabel("Truth (synthetic label)")
    ax.set_title("Confusion matrix at the BLOCK threshold (test)")
    fig.tight_layout(); fig.savefig(os.path.join(args.out, "confusion_matrix_test.png"), dpi=130); plt.close(fig)

    result["runtime_seconds"] = round(time.time() - t0, 1)
    with open(os.path.join(args.out, "evaluation.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(json.dumps({k: result[k] for k in ("thresholds_recomputed_from_validation", "scorer_parity_vs_xgboost",
                                             "metrics")}, indent=2))
    print(pd.DataFrame(result["c1_decisions_test"]).round(4).to_string(index=False))
    print(json.dumps(result["simulated_dispositions_test"], indent=2))


if __name__ == "__main__":
    main()
