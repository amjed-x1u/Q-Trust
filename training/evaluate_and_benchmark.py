"""Evaluation, false-positive analysis and benchmark for Q-TRUST Student DZ.

Everything uses the SAME chronological split as train_student_dz.py:
  train 1-350 | distill 351-430 | validation 431-495 | test 496-744

Selection rules (no test-set selection):
  * Any threshold is chosen on VALIDATION only.
  * The test window is reported, never used to pick a threshold.

Usage (from the project folder, with the training venv):
  .venv_train\\Scripts\\python.exe training\\evaluate_and_benchmark.py ^
      --data training\\data\\qtrust_dz_synthetic.csv --out reports
"""
import argparse, json, os, platform, sys, time

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_recall_curve,
                             roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qtrust_portable import QTrustPortableModel  # noqa: E402  (the one shared engine)
from train_student_dz import CATEGORIES, SPLITS, features, RECALL_TARGET  # noqa: E402

AMOUNT_BINS = [0, 100, 500, 1_000, 5_000, 20_000, 100_000, float("inf")]
AMOUNT_LABELS = ["<100", "100-500", "500-1k", "1k-5k", "5k-20k", "20k-100k", ">=100k"]


def confusion(y, pred):
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"TP": int(tp), "FP": int(fp), "TN": int(tn), "FN": int(fn)}


def full_metrics(y, s, thr):
    """Complete metric set at a fixed threshold. Threshold must come from validation."""
    pred = (s >= thr).astype(int)
    c = confusion(y, pred)
    tp, fp, tn, fn = c["TP"], c["FP"], c["TN"], c["FN"]
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {
        "threshold": float(thr),
        "precision": prec, "recall": rec,
        "F1": float(f1_score(y, pred, zero_division=0)),
        "AP_PR_AUC": float(average_precision_score(y, s)),
        "ROC_AUC": float(roc_auc_score(y, s)),
        "FPR": fp / (fp + tn) if fp + tn else 0.0,
        "FNR": fn / (fn + tp) if fn + tp else 0.0,
        "alert_rate": float(pred.mean()),
        "confusion_matrix": c,
        "n": int(len(y)), "frauds": int(y.sum()),
    }


def _sweep(y, s):
    """Vectorised counts at every distinct score u: (uniq_desc, n_ge, pos_ge, n_pos)."""
    order = np.argsort(s, kind="stable")
    s_asc, y_asc = s[order], y[order]
    cum_pos = np.concatenate([[0], np.cumsum(y_asc)])
    uniq_desc = np.unique(s)[::-1]
    idx = np.searchsorted(s_asc, uniq_desc, side="left")
    n_ge = len(s) - idx
    pos_ge = cum_pos[-1] - cum_pos[idx]
    return uniq_desc, n_ge, pos_ge, int(cum_pos[-1])


def pick_threshold_fast(y, s, target):
    """Same rule as train_student_dz.pick_threshold (lowest-FP threshold with recall >= target),
    vectorised so it runs on 80k+ distinct scores. Verified equal on the student scores."""
    uniq, _, pos_ge, n_pos = _sweep(y, s)
    ok = np.where(pos_ge / max(1, n_pos) >= target)[0]
    if len(ok) == 0:
        return float(uniq[-1] / 2)
    i = ok[0]
    lower = uniq[i + 1] if i + 1 < len(uniq) else 0.0
    return float((uniq[i] + lower) / 2)


def threshold_for_precision(y, s, target):
    """Lowest threshold (between distinct scores) whose validation precision >= target (max recall)."""
    uniq, n_ge, pos_ge, _ = _sweep(y, s)
    prec = np.where(n_ge > 0, pos_ge / np.maximum(n_ge, 1), 0.0)
    ok = np.where(prec >= target)[0]
    if len(ok) == 0:
        return None
    i = ok[-1]  # lowest score with precision still >= target
    lower = uniq[i + 1] if i + 1 < len(uniq) else 0.0
    return float((uniq[i] + lower) / 2)


def timed_predict_ms(fn, X, repeats=1):
    t0 = time.perf_counter()
    for _ in range(repeats):
        fn(X)
    return (time.perf_counter() - t0) * 1000 / repeats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "training", "data", "qtrust_dz_synthetic.csv"))
    ap.add_argument("--model", default=os.path.join(ROOT, "model", "qtrust_student_dz_portable.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "reports"))
    ap.add_argument("--skip-benchmark", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    df = pd.read_csv(a.data)
    scen_path = a.data.replace(".csv", "_scenarios.csv")
    df["_scenario"] = pd.read_csv(scen_path)["scenario"].to_numpy()
    part = {k: df[(df.step >= lo) & (df.step <= hi)].reset_index(drop=True) for k, (lo, hi) in SPLITS.items()}
    Xtr, ytr = features(part["train"]), part["train"].isFraud.to_numpy()
    Xdi, ydi = features(part["distill"]), part["distill"].isFraud.to_numpy()
    Xva, yva = features(part["validation"]), part["validation"].isFraud.to_numpy()
    Xte, yte = features(part["test"]), part["test"].isFraud.to_numpy()

    # ------------------------------------------------------------ deployed model (no refit)
    model = QTrustPortableModel(a.model, policy_path=os.path.join(ROOT, "model", "decision_policy.json"))
    test_rows = part["test"]
    val_rows = part["validation"]
    s_va = np.array([model.predict_score(r) for r in val_rows[["type", "amount", "oldbalanceOrg", "oldbalanceDest"]].to_dict("records")])
    s_te = np.array([model.predict_score(r) for r in test_rows[["type", "amount", "oldbalanceOrg", "oldbalanceDest"]].to_dict("records")])
    thr = model.policy.t_review

    report = {
        "generated_by": "training/evaluate_and_benchmark.py",
        "environment": {"python": platform.python_version(), "sklearn": sklearn.__version__,
                        "numpy": np.__version__, "pandas": pd.__version__},
        "data": {"file": os.path.basename(a.data), "splits": {k: {"steps": list(v), "rows": int(len(part[k])),
                 "frauds": int(part[k].isFraud.sum())} for k, v in SPLITS.items()}},
        "threshold_policy": {"t_review": thr, "t_block": model.policy.t_block,
                             "block_enabled": model.policy.block_enabled,
                             "selection": "validation only: lowest FP with validation recall >= 0.90"},
        "student_dz": {"validation": full_metrics(yva, s_va, thr), "test": full_metrics(yte, s_te, thr)},
    }

    # Check: the portable scorer and the card's recorded metrics must agree (reproduction gate).
    card = json.load(open(os.path.join(ROOT, "model", "model_card.json"), encoding="utf-8"))
    recorded = card["results"]["student_dz"]["test"]
    report["reproduction_check"] = {
        "recorded_test_TP_FP_FN": [recorded["TP"], recorded["FP"], recorded["FN"]],
        "recomputed_test_TP_FP_FN": [report["student_dz"]["test"]["confusion_matrix"][k] for k in ("TP", "FP", "FN")],
        "recorded_test_AP": recorded["AP"], "recomputed_test_AP": report["student_dz"]["test"]["AP_PR_AUC"],
        "match": (recorded["TP"], recorded["FP"], recorded["FN"]) ==
                 tuple(report["student_dz"]["test"]["confusion_matrix"][k] for k in ("TP", "FP", "FN"))
                 and abs(recorded["AP"] - report["student_dz"]["test"]["AP_PR_AUC"]) < 1e-9,
    }

    # Latency of the production path (portable engine, one transaction at a time)
    sample = test_rows.sample(n=5000, random_state=2026)[["type", "amount", "oldbalanceOrg", "oldbalanceDest"]].to_dict("records")
    lat = []
    for r in sample:
        t0 = time.perf_counter()
        model.predict_transaction(r)
        lat.append((time.perf_counter() - t0) * 1000)
    report["latency_ms_portable_engine"] = {"mean": float(np.mean(lat)), "p95": float(np.percentile(lat, 95)),
                                            "p99": float(np.percentile(lat, 99)), "samples": len(lat),
                                            "note": "pure Python per-transaction call on this machine"}

    # Three-level policy distribution (BLOCK disabled => zero BLOCK decisions)
    def level_counts(scores, y):
        dec = np.array([model.policy.decide(s) for s in scores])
        return {d: {"count": int((dec == d).sum()), "frauds": int(((dec == d) & (y == 1)).sum())}
                for d in ("APPROVE", "REVIEW", "BLOCK")}
    report["three_level_distribution"] = {"validation": level_counts(s_va, yva), "test": level_counts(s_te, yte)}

    # Candidate BLOCK thresholds: chosen on VALIDATION, shown on test for transparency only (NOT enabled)
    cands = {}
    for pt in (0.5, 0.8, 0.9):
        t_b = threshold_for_precision(yva, s_va, pt)
        if t_b is None or t_b <= thr:
            cands[f"val_precision>={pt}"] = {"threshold": t_b, "note": "no validation threshold reaches this precision above T_review"}
            continue
        cands[f"val_precision>={pt}"] = {"validation": full_metrics(yva, s_va, t_b),
                                         "test_reported_only": full_metrics(yte, s_te, t_b)}
    report["candidate_block_thresholds"] = cands

    # Precision/recall trade-off sweep (validation selects; test shown)
    sweep = []
    for rt in (0.5, 0.6, 0.7, 0.8, 0.9, 0.95):
        t_r = pick_threshold_fast(yva, s_va, rt)
        sweep.append({"val_recall_target": rt,
                      "validation": {k: full_metrics(yva, s_va, t_r)[k] for k in ("threshold", "precision", "recall", "FPR", "alert_rate")},
                      "test_reported_only": {k: full_metrics(yte, s_te, t_r)[k] for k in ("precision", "recall", "FPR", "alert_rate", "confusion_matrix")}})
    report["precision_recall_tradeoff"] = sweep

    # ------------------------------------------------------------ false-positive analysis (test)
    tdf = test_rows.copy()
    tdf["score"] = s_te
    tdf["flag"] = s_te >= thr
    legit = tdf[tdf.isFraud == 0]
    fp_df = legit[legit.flag]
    ratio = np.where(tdf.oldbalanceOrg > 0, tdf.amount / np.where(tdf.oldbalanceOrg > 0, tdf.oldbalanceOrg, 1), 0.0)
    tdf["ratio"] = ratio
    fa = {
        "total_false_positives": int(len(fp_df)),
        "legitimate_transactions": int(len(legit)),
        "by_type": {},
        "by_amount_dzd": {},
        "by_balance_pattern": {},
        "by_fraud_scenario_flagged_frauds_only": {},
    }
    for t in CATEGORIES:
        sub = tdf[tdf.type == t]
        leg = sub[sub.isFraud == 0]
        fa["by_type"][t] = {"legit": int(len(leg)), "false_positives": int(leg.flag.sum()),
                            "fp_rate_within_type": float(leg.flag.mean()) if len(leg) else None,
                            "share_of_all_fp": float(leg.flag.sum() / max(1, len(fp_df)))}
    bins = pd.cut(tdf.amount, AMOUNT_BINS, labels=AMOUNT_LABELS, right=False)
    for lab in AMOUNT_LABELS:
        sub = tdf[(bins == lab) & (tdf.isFraud == 0)]
        fa["by_amount_dzd"][lab] = {"legit": int(len(sub)), "false_positives": int(sub.flag.sum()),
                                    "fp_rate": float(sub.flag.mean()) if len(sub) else None}
    patterns = {
        "oldbalanceDest_is_zero": tdf.oldbalanceDest == 0,
        "amount_ge_90pct_of_sender_balance": (tdf.oldbalanceOrg > 0) & (tdf.ratio >= 0.9),
        "sender_balance_zero": tdf.oldbalanceOrg == 0,
        "amount_exceeds_sender_balance": tdf.amount > tdf.oldbalanceOrg,
    }
    for name, mask in patterns.items():
        sub = tdf[mask & (tdf.isFraud == 0)]
        fa["by_balance_pattern"][name] = {"legit": int(len(sub)), "false_positives": int(sub.flag.sum()),
                                          "fp_rate": float(sub.flag.mean()) if len(sub) else None}
    sc = tdf["_scenario"]
    for k in sorted(set(sc)):
        if k == "legit":
            continue
        sub = tdf[sc == k]
        fa["by_fraud_scenario_flagged_frauds_only"][k] = {"frauds": int(len(sub)), "detected": int(sub.flag.sum()),
                                                          "recall": float(sub.flag.mean())}
    fa["note"] = ("False positives are legitimate test transactions whose score is >= T_review. "
                  "The breakdown is descriptive; it was not used to choose any threshold.")
    report["false_positive_analysis_test"] = fa

    # ------------------------------------------------------------ benchmark (identical splits)
    if not a.skip_benchmark:
        report["benchmark"] = benchmark(Xtr, ytr, Xdi, ydi, Xva, yva, Xte, yte, model, s_va, s_te, test_rows)

    # Curves for the report (validation for selection, test for display)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        p, r, _ = precision_recall_curve(yte, s_te)
        fig, ax = plt.subplots(figsize=(7, 5))
        ax.plot(r, p, label=f"Student DZ (test) AP={report['student_dz']['test']['AP_PR_AUC']:.3f}")
        ax.axhline(yte.mean(), color="grey", ls="--", label="No-skill baseline")
        ax.set_xlabel("Recall"); ax.set_ylabel("Precision")
        ax.set_title("Precision-Recall curve, test window (steps 496-744)")
        ax.legend(); ax.grid(alpha=.3)
        fig.tight_layout(); fig.savefig(os.path.join(a.out, "pr_curve_test.png"), dpi=130)
        plt.close(fig)
        c = report["student_dz"]["test"]["confusion_matrix"]
        fig, ax = plt.subplots(figsize=(4.5, 4))
        ax.imshow([[c["TN"], c["FP"]], [c["FN"], c["TP"]]], cmap="Blues")
        for (i, j), v in np.ndenumerate([[c["TN"], c["FP"]], [c["FN"], c["TP"]]]):
            ax.text(j, i, f"{v:,}", ha="center", va="center", color="black")
        ax.set_xticks([0, 1], ["Pred. legit", "Pred. flagged"]); ax.set_yticks([0, 1], ["Actual legit", "Actual fraud"])
        ax.set_title(f"Confusion matrix, test, T_review={thr:.6f}")
        fig.tight_layout(); fig.savefig(os.path.join(a.out, "confusion_matrix_test.png"), dpi=130)
        plt.close(fig)
        report["figures"] = ["pr_curve_test.png", "confusion_matrix_test.png"]
    except ImportError:
        report["figures"] = "matplotlib not installed: figures skipped"

    with open(os.path.join(a.out, "evaluation_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=float)
    print(json.dumps({"reproduction_check": report["reproduction_check"],
                      "test": {k: report["student_dz"]["test"][k] for k in ("AP_PR_AUC", "ROC_AUC", "precision", "recall", "F1", "FPR", "FNR")},
                      "confusion": report["student_dz"]["test"]["confusion_matrix"]}, indent=2))


def benchmark(Xtr, ytr, Xdi, ydi, Xva, yva, Xte, yte, student, s_va_student, s_te_student, test_rows):
    """Alternatives trained on train+distill HARD labels; thresholds from validation (recall 0.90); test reported."""
    Xfit = np.vstack([Xtr, Xdi])
    yfit = np.concatenate([ytr, ydi])
    candidates = {
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=1.0)),
        "decision_tree_depth14": DecisionTreeClassifier(max_depth=14, min_samples_leaf=20, random_state=2026),
        "random_forest_100": RandomForestClassifier(n_estimators=100, max_depth=14, min_samples_leaf=20,
                                                    n_jobs=-1, random_state=2026),
        "hist_gradient_boosting": HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08,
                                                                 max_leaf_nodes=31, l2_regularization=1.0,
                                                                 random_state=2026),
    }
    out = {}
    for name, est in candidates.items():
        t0 = time.perf_counter()
        est.fit(Xfit, yfit)
        fit_s = time.perf_counter() - t0
        s_va = est.predict_proba(Xva)[:, 1]
        s_te = est.predict_proba(Xte)[:, 1]
        thr = pick_threshold_fast(yva, s_va, RECALL_TARGET)
        t1 = time.perf_counter()
        est.predict_proba(Xte)
        batch_ms_per_row = (time.perf_counter() - t1) * 1000 / len(Xte)
        out[name] = {
            "fit_seconds": round(fit_s, 2),
            "batch_inference_ms_per_row": batch_ms_per_row,
            "validation": full_metrics(yva, s_va, thr),
            "test": full_metrics(yte, s_te, thr),
        }
    out["student_dz_deployed"] = {
        "validation": full_metrics(yva, s_va_student, student.policy.t_review),
        "test": full_metrics(yte, s_te_student, student.policy.t_review),
        "note": "Distilled from a gradient-boosting teacher with soft targets; not refit here.",
    }
    out["_notes"] = [
        "All models use the same chronological split and the same 12 engineered features.",
        "Alternatives use hard labels from train+distill; Student DZ uses teacher soft targets.",
        "Threshold for each model = lowest-FP threshold with validation recall >= 0.90 (validation only).",
        "Interpretability: Logistic regression (coefficients), decision tree (path), random forest and "
        "gradient boosting (no single path; need SHAP or permutation methods).",
    ]
    return out


if __name__ == "__main__":
    main()
