# train_student_dz.py
# Trains "Student DZ" (Teacher -> Student distillation) on the SYNTHETIC DZD dataset,
# with the SAME feature pipeline as Student D-C so qtrust_portable.py works unchanged.
# Evaluates against Student C and Student D-C on the same time-based test window.
#
# Usage: python train_student_dz.py --data data/qtrust_dz_synthetic.csv --out artifacts

import argparse, hashlib, json, os, platform, time
import numpy as np
import pandas as pd
import joblib
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.tree import DecisionTreeRegressor
from sklearn.metrics import (average_precision_score, roc_auc_score, brier_score_loss,
                             confusion_matrix, precision_score, recall_score)

CATEGORIES = ["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"]
RAW = ["amount", "type", "oldbalanceOrg", "oldbalanceDest"]
FEATURE_NAMES = ["log_amount", "log_oldbalanceOrg", "log_oldbalanceDest", "log_amount_to_orig_balance_safe",
                 "signed_log_balance_difference", "amount_exceeds_orig_balance", "orig_balance_zero"] + \
                [f"type_{c}" for c in CATEGORIES]
SPLITS = {"train": (1, 350), "distill": (351, 430), "validation": (431, 495), "test": (496, 744)}
RECALL_TARGET = 0.90  # threshold policy: lowest-FP threshold reaching this recall on validation


def features(df):
    """Identical to qtrust_portable.QTrustPortableModel.predict_score (same order)."""
    a = df["amount"].to_numpy(float)
    o = df["oldbalanceOrg"].to_numpy(float)
    d = df["oldbalanceDest"].to_numpy(float)
    ratio = np.where(o > 0, a / np.where(o > 0, o, 1), 0.0)
    diff = o - d
    cols = [np.log1p(a), np.log1p(o), np.log1p(d), np.log1p(ratio),
            np.sign(diff) * np.log1p(np.abs(diff)), (a > o).astype(float), (o == 0).astype(float)]
    cols += [(df["type"].to_numpy() == c).astype(float) for c in CATEGORIES]
    return np.column_stack(cols)


def metrics(y, s, thr):
    pred = (s >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"AP": float(average_precision_score(y, s)), "ROC_AUC": float(roc_auc_score(y, s)),
            "Brier": float(brier_score_loss(y, np.clip(s, 0, 1))),
            "precision": float(precision_score(y, pred, zero_division=0)),
            "recall": float(recall_score(y, pred, zero_division=0)),
            "TP": int(tp), "FP": int(fp), "TN": int(tn), "FN": int(fn), "threshold": float(thr)}


def pick_threshold(y, s, target):
    """Lowest-FP threshold with recall >= target, placed BETWEEN distinct scores (never on a leaf value)."""
    uniq = np.unique(s)[::-1]  # descending
    best = None
    for i, u in enumerate(uniq):
        rec = ((s >= u) & (y == 1)).sum() / max(1, (y == 1).sum())
        if rec >= target:
            lower = uniq[i + 1] if i + 1 < len(uniq) else 0.0
            best = float((u + lower) / 2)
            break
    return best if best is not None else float(uniq[-1] / 2)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/qtrust_dz_synthetic.csv")
    ap.add_argument("--student-c", default=None)
    ap.add_argument("--dc-portable", default=None)
    ap.add_argument("--out", default="artifacts")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()

    df = pd.read_csv(a.data)
    scen_path = a.data.replace(".csv", "_scenarios.csv")
    df["_scenario"] = pd.read_csv(scen_path)["scenario"].to_numpy() if os.path.exists(scen_path) else "n/a"
    part = {k: df[(df.step >= lo) & (df.step <= hi)].reset_index(drop=True) for k, (lo, hi) in SPLITS.items()}
    split_info = {k: {"steps": list(SPLITS[k]), "rows": len(v), "frauds": int(v.isFraud.sum())} for k, v in part.items()}
    print("splits:", json.dumps(split_info))

    Xtr, ytr = features(part["train"]), part["train"].isFraud.to_numpy()
    Xdi, ydi = features(part["distill"]), part["distill"].isFraud.to_numpy()
    Xva, yva = features(part["validation"]), part["validation"].isFraud.to_numpy()
    Xte, yte = features(part["test"]), part["test"].isFraud.to_numpy()

    # 1) Teacher: gradient boosting on the train window
    teacher_params = dict(max_iter=300, learning_rate=0.08, max_leaf_nodes=31, l2_regularization=1.0, random_state=2026)
    teacher = HistGradientBoostingClassifier(**teacher_params).fit(Xtr, ytr)
    # out-of-fold teacher probabilities on train (avoid in-sample overconfidence)
    oof = cross_val_predict(HistGradientBoostingClassifier(**teacher_params), Xtr, ytr,
                            cv=StratifiedKFold(5, shuffle=True, random_state=2026), method="predict_proba")[:, 1]
    p_di = teacher.predict_proba(Xdi)[:, 1]

    # 2) Student: shallow-enough regression tree on soft targets (0.5 * label + 0.5 * teacher)
    Xs = np.vstack([Xtr, Xdi])
    ys = np.concatenate([0.5 * ytr + 0.5 * oof, 0.5 * ydi + 0.5 * p_di])
    student = DecisionTreeRegressor(max_depth=14, min_samples_leaf=20, random_state=2026).fit(Xs, ys)

    s_va = student.predict(Xva)
    thr = pick_threshold(yva, s_va, RECALL_TARGET)
    s_te = student.predict(Xte)
    t_va, t_te = teacher.predict_proba(Xva)[:, 1], teacher.predict_proba(Xte)[:, 1]
    t_thr = pick_threshold(yva, t_va, RECALL_TARGET)

    res = {"student_dz": {"validation": metrics(yva, s_va, thr), "test": metrics(yte, s_te, thr)},
           "teacher_dz": {"validation": metrics(yva, t_va, t_thr), "test": metrics(yte, t_te, t_thr)}}

    # per-scenario recall on test
    sc = part["test"]["_scenario"].to_numpy()
    res["student_dz"]["test_recall_by_scenario"] = {
        k: {"frauds": int((sc == k).sum()), "detected": int(((sc == k) & (s_te >= thr)).sum())}
        for k in sorted(set(sc)) if k != "legit"}
    res["student_dz"]["test_alert_rate_by_type"] = {
        t: round(float((s_te[part["test"].type.to_numpy() == t] >= thr).mean()), 5) for t in CATEGORIES}

    # 3) Simple rule baseline (the PaySim shortcut) on the same test window
    rule = (part["test"].type.isin(["TRANSFER", "CASH_OUT"]) & (part["test"].amount <= part["test"].oldbalanceOrg)).astype(float).to_numpy()
    res["baseline_rule_transfer_cashout_no_overdraft"] = {"test": metrics(yte, rule, 0.5)}

    # 4) Existing PaySim models on the DZ test window (their own PaySim thresholds)
    if a.student_c:
        try:
            bundle = joblib.load(a.student_c)
            m, pre = bundle["model"], bundle["preprocessor"]
            thr_c = float(bundle.get("decision_threshold", bundle.get("threshold")))
            s_c = m.predict(pre.transform(part["test"][RAW]))
            res["student_c_paysim"] = {"test": metrics(yte, s_c, thr_c)}
        except Exception as e:
            res["student_c_paysim"] = {"error": f"{type(e).__name__}: {e}"}
    if a.dc_portable:
        import sys
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # project root: the one shared engine
        from qtrust_portable import QTrustPortableModel
        dc = QTrustPortableModel(a.dc_portable)
        s_dc = np.array([dc.predict_score(r) for r in part["test"][RAW].to_dict("records")])
        res["student_dc_paysim"] = {"test": metrics(yte, s_dc, dc.threshold)}

    # 5) Save artifacts
    imp = dict(sorted(zip(FEATURE_NAMES, map(float, student.feature_importances_)), key=lambda x: -x[1]))
    meta = {
        "project": "Q-Trust", "model_name": "Student DZ", "model_type": "DecisionTreeRegressor",
        "version": "1.0.0", "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "data": {"file": os.path.basename(a.data), "sha256": sha256(a.data),
                 "status": "SYNTHETIC (PaySim structure, DZD amounts calibrated on public Algerian aggregates)",
                 "splits": split_info},
        "currency": "DZD", "threshold": thr, "threshold_policy": f"lowest-FP threshold with validation recall >= {RECALL_TARGET}, set between two distinct scores",
        "feature_columns": RAW, "feature_names_internal": FEATURE_NAMES, "categories": CATEGORIES,
        "excluded_columns": ["newbalanceOrig", "newbalanceDest", "isFlaggedFraud", "nameOrig", "nameDest", "step"],
        "student_params": student.get_params(), "teacher_params": teacher_params,
        "tree": {"depth": int(student.get_depth()), "leaves": int(student.get_n_leaves()), "nodes": int(student.tree_.node_count)},
        "feature_importances": imp, "results": res,
        "environment": {"python": platform.python_version(), "sklearn": sklearn.__version__, "numpy": np.__version__},
        "decision_policy": "risk_score < threshold -> APPROVE; risk_score >= threshold -> REVIEW (verification recommended, NOT proven fraud)",
        "limitations": [
            "Trained and evaluated on synthetic data only; no real Algerian or QR transaction was used.",
            "Fraud scenarios and fraud rate (0.2%) are assumptions written into the generator; the model learns these rules.",
            "Only QR payment mean (~827 DA), the 100 DA minimum and the 500,000 DA daily ceiling come from public sources.",
            "High test scores do not prove real-world fraud detection ability.",
            "Must be re-validated on real, anonymised institutional data before any operational use.",
        ],
    }
    joblib.dump({"model": student, "metadata": meta}, os.path.join(a.out, "qtrust_student_dz.joblib"))
    tree = student.tree_
    portable = {"project": "Q-Trust", "model_name": "Student DZ", "model_type": "DecisionTreeRegressor", "version": "1.0.0",
                "currency": "DZD", "threshold": thr, "feature_columns": RAW,
                "engineered_features": ["amount_to_orig_balance_safe", "balance_difference",
                                        "amount_exceeds_orig_balance", "orig_balance_zero"],
                "categories": CATEGORIES,
                "transformation": {"numeric": "log1p", "signed_numeric": "sign(x) * log1p(abs(x))",
                                   "binary": "passthrough", "categorical": "one_hot"},
                "tree": {"children_left": tree.children_left.tolist(), "children_right": tree.children_right.tolist(),
                         "feature": tree.feature.tolist(), "threshold": tree.threshold.tolist(),
                         "value": tree.value[:, 0, 0].tolist()}}
    with open(os.path.join(a.out, "qtrust_student_dz_portable.json"), "w") as f:
        json.dump(portable, f)
    with open(os.path.join(a.out, "model_card.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False, default=str)
    print(json.dumps(res, indent=1))
    print("tree:", meta["tree"], "threshold:", thr, "time_s:", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
