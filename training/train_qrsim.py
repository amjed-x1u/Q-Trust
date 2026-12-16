"""Train and evaluate Q-TRUST QR models on QR-Sim DZ (synthetic).

Split by time: days 0-62 train (70 %), 63-80 validation (20 %), 81-89 test (10 %).
Thresholds are chosen on validation. The test window is scored once at the end.
Metrics are reported at the dataset's fraud rate AND at a realistic fraud rate (0.5 %),
because precision depends on how rare fraud is.
"""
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
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score, roc_curve, accuracy_score)

from features_qrsim import FEATURES, QR_FEATURES, build

OUT = sys.argv[1] if len(sys.argv) > 1 else "results"
os.makedirs(OUT, exist_ok=True)
t0 = time.time()
raw = pd.read_parquet("qrsim_dz_raw.parquet")
day = raw.t.values // 86400
tr_raw = raw[day <= 62]
cat_med = tr_raw[tr_raw.isFraud == 0].groupby("category").amount.median().to_dict()  # train, normal rows only
df, X, _ = build(raw, cat_med)
y = df.isFraud.values
d = df.t.values // 86400
tr, va, te = d <= 62, (d >= 63) & (d <= 80), d >= 81
print(f"rows {len(df):,} | frauds {y.sum():,} ({y.mean():.2%})")
for name, m in (("train", tr), ("validation", va), ("test", te)):
    print(f"  {name:10s} rows {m.sum():8,} frauds {y[m].sum():6,} ({y[m].mean():.2%})")


def fit_xgb(cols):
    model = xgb.XGBClassifier(n_estimators=3000, learning_rate=0.05, max_depth=6, min_child_weight=10,
                              subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0, eval_metric=["logloss", "aucpr"],
                              early_stopping_rounds=150, tree_method="hist", n_jobs=2, random_state=42)
    model.fit(X.loc[tr, cols], y[tr], eval_set=[(X.loc[tr, cols], y[tr]), (X.loc[va, cols], y[va])], verbose=False)
    return model


def best_f1_threshold(yv, p):
    P, R, T = precision_recall_curve(yv, p)
    f1 = 2 * P * R / np.maximum(P + R, 1e-12)
    i = int(np.nanargmax(f1[:-1]))
    return float(T[i])


def threshold_for_recall(yv, p, target):
    P, R, T = precision_recall_curve(yv, p)
    ok = np.flatnonzero(R[:-1] >= target)
    return float(T[ok[-1]])


def metrics(yt, pred, p):
    return dict(accuracy=accuracy_score(yt, pred), precision=precision_score(yt, pred, zero_division=0),
                recall=recall_score(yt, pred), f1=f1_score(yt, pred), AP=average_precision_score(yt, p),
                ROC_AUC=roc_auc_score(yt, p))


def realistic(yt, p, thr, rate=0.005, reps=50):
    """Keep every normal test row, sample frauds so they are `rate` of the set. Average over draws."""
    rng = np.random.default_rng(7)
    norm, fr = np.flatnonzero(yt == 0), np.flatnonzero(yt == 1)
    k = max(1, int(round(rate / (1 - rate) * len(norm))))
    rows = []
    for _ in range(reps):
        idx = np.r_[norm, rng.choice(fr, k, replace=False)]
        rows.append(metrics(yt[idx], p[idx] >= thr, p[idx]))
    return {kk: float(np.mean([r[kk] for r in rows])) for kk in rows[0]}


results, store = [], {}
configs = {
    "XGBoost (all features)": FEATURES,
    "XGBoost without QR features": [f for f in FEATURES if f not in QR_FEATURES],
}
for name, cols in configs.items():
    m = fit_xgb(cols)
    pv = m.predict_proba(X.loc[va, cols])[:, 1]
    thr = best_f1_threshold(y[va], pv)
    pt = m.predict_proba(X.loc[te, cols])[:, 1]
    store[name] = dict(model=m, cols=cols, pv=pv, pt=pt, thr=thr)
    results.append(dict(model=name, split="validation", threshold=thr, **metrics(y[va], pv >= thr, pv)))
    results.append(dict(model=name, split="test (8% fraud)", threshold=thr, **metrics(y[te], pt >= thr, pt)))
    results.append(dict(model=name, split="test (0.5% fraud)", threshold=thr, **realistic(y[te], pt, thr)))
    print(f"{name}: {m.best_iteration + 1} trees, {time.time() - t0:.0f}s")

rf = RandomForestClassifier(n_estimators=300, min_samples_leaf=5, max_features="sqrt", n_jobs=2, random_state=42,
                            class_weight="balanced_subsample")
rf.fit(X.loc[tr, FEATURES], y[tr])
pv = rf.predict_proba(X.loc[va, FEATURES])[:, 1]; thr = best_f1_threshold(y[va], pv)
pt = rf.predict_proba(X.loc[te, FEATURES])[:, 1]
store["Random Forest (all features)"] = dict(model=rf, cols=FEATURES, pv=pv, pt=pt, thr=thr)
results.append(dict(model="Random Forest (all features)", split="validation", threshold=thr, **metrics(y[va], pv >= thr, pv)))
results.append(dict(model="Random Forest (all features)", split="test (8% fraud)", threshold=thr, **metrics(y[te], pt >= thr, pt)))
results.append(dict(model="Random Forest (all features)", split="test (0.5% fraud)", threshold=thr, **realistic(y[te], pt, thr)))
print(f"Random Forest done, {time.time() - t0:.0f}s")

res = pd.DataFrame(results)
res.to_csv(f"{OUT}/metrics.csv", index=False)
pd.set_option("display.width", 200)
print(res.round(4).to_string(index=False))

# ---------------------------------------------------------------- chosen model: XGBoost (all features)
best = store["XGBoost (all features)"]
m, cols, pv, pt, thr = best["model"], best["cols"], best["pv"], best["pt"], best["thr"]
t_review = thr                                           # best F1 on validation
# friction budget: at most 10 % of validation transactions get any extra step (VERIFY or REVIEW)
t_verify = min(float(np.quantile(pv, 0.90)), t_review * 0.5)
levels = np.where(pt >= t_review, "REVIEW", np.where(pt >= t_verify, "VERIFY", "APPROVE"))
three = []
for lv in ("APPROVE", "VERIFY", "REVIEW"):
    sel = levels == lv
    three.append(dict(decision=lv, transactions=int(sel.sum()), share_tx=float(sel.mean()),
                      frauds=int(y[te][sel].sum()), share_frauds=float(y[te][sel].sum() / y[te].sum()),
                      precision=float(y[te][sel].mean()) if sel.any() else 0.0))
three = pd.DataFrame(three); three.to_csv(f"{OUT}/three_level_test.csv", index=False)
print(f"\nThree levels on test (T_verify {t_verify:.4f}: 10 % friction budget on validation; T_review {t_review:.4f}: val best F1)")
print(three.round(4).to_string(index=False))

scen = df.scenario.values[te]
names = {1: "QR sticker replacement", 2: "Wrong beneficiary (label)", 3: "Social engineering P2P",
         4: "Account takeover", 5: "Fake merchant"}
per = [dict(scenario=names[s], frauds=int((scen == s).sum()), caught_REVIEW=float((pt[scen == s] >= t_review).mean()),
            caught_VERIFY_or_REVIEW=float((pt[scen == s] >= t_verify).mean())) for s in names]
per = pd.DataFrame(per); per.to_csv(f"{OUT}/recall_by_scenario.csv", index=False)
print("\nRecall by fraud scenario (test)"); print(per.round(3).to_string(index=False))

# importance (mean |contribution| on the test set)
contrib = m.get_booster().predict(xgb.DMatrix(X.loc[te, cols]), pred_contribs=True)
imp = pd.Series(np.abs(contrib[:, :-1]).mean(0), index=cols).sort_values(ascending=False)
imp.to_csv(f"{OUT}/shap_importance.csv", header=["mean_abs_shap"])

# ---------------------------------------------------------------- charts
cm = confusion_matrix(y[te], pt >= thr)
fig, ax = plt.subplots(1, 2, figsize=(11, 4.4))
for a, mat, title, fmt in ((ax[0], cm, "Counts", "{:,}"), (ax[1], cm / cm.sum(1, keepdims=True), "Row-normalised", "{:.1%}")):
    a.imshow(mat, cmap="Blues")
    for i in range(2):
        for j in range(2):
            a.text(j, i, fmt.format(mat[i, j]), ha="center", va="center",
                   color="white" if mat[i, j] > mat.max() / 2 else "black", fontsize=12)
    a.set_xticks([0, 1], ["Normal", "Fraud"]); a.set_yticks([0, 1], ["Normal", "Fraud"])
    a.set_xlabel("Predicted"); a.set_ylabel("Actual"); a.set_title(title)
fig.suptitle(f"XGBoost, test set (days 81-89), threshold {thr:.3f} from validation")
fig.tight_layout(); fig.savefig(f"{OUT}/confusion_matrix.png", dpi=130); plt.close(fig)

fig, ax = plt.subplots(1, 2, figsize=(11, 4.4))
for name, s in store.items():
    P, R, _ = precision_recall_curve(y[te], s["pt"]); ax[0].plot(R, P, label=f"{name} (AP {average_precision_score(y[te], s['pt']):.3f})")
    f, tp, _ = roc_curve(y[te], s["pt"]); ax[1].plot(f, tp, label=f"{name} (AUC {roc_auc_score(y[te], s['pt']):.3f})")
ax[0].set_xlabel("Recall"); ax[0].set_ylabel("Precision"); ax[0].set_title("Precision-Recall (test)"); ax[0].legend(fontsize=8)
ax[1].plot([0, 1], [0, 1], "k:", lw=1); ax[1].set_xlabel("False positive rate"); ax[1].set_ylabel("True positive rate")
ax[1].set_title("ROC (test)"); ax[1].legend(fontsize=8)
fig.tight_layout(); fig.savefig(f"{OUT}/pr_roc_curves.png", dpi=130); plt.close(fig)

P, R, T = precision_recall_curve(y[va], pv)
F1 = 2 * P * R / np.maximum(P + R, 1e-12)
fig, a = plt.subplots(figsize=(7, 4.4))
a.plot(T, P[:-1], label="Precision"); a.plot(T, R[:-1], label="Recall"); a.plot(T, F1[:-1], label="F1")
a.axvline(t_verify, color="tab:blue", ls=":", label=f"T_verify {t_verify:.3f}")
a.axvline(t_review, color="tab:red", ls="--", label=f"T_review {t_review:.3f}")
a.set_xlabel("Threshold"); a.set_title("Validation: metrics against the threshold"); a.legend(fontsize=8)
fig.tight_layout(); fig.savefig(f"{OUT}/threshold_curve.png", dpi=130); plt.close(fig)

ev = m.evals_result()
fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
for k, lab in (("validation_0", "train"), ("validation_1", "validation")):
    ax[0].plot(ev[k]["logloss"], label=lab); ax[1].plot(ev[k]["aucpr"], label=lab)
ax[0].set_title("Log loss"); ax[1].set_title("AUC-PR")
for a in ax:
    a.axvline(m.best_iteration, color="grey", ls=":"); a.set_xlabel("Trees"); a.legend()
fig.tight_layout(); fig.savefig(f"{OUT}/learning_curves.png", dpi=130); plt.close(fig)

fig, a = plt.subplots(figsize=(7, 6))
imp[::-1].plot.barh(ax=a, color="#4F7CFF"); a.set_title("Mean |SHAP| on the test set"); a.set_xlabel("Effect on log-odds")
fig.tight_layout(); fig.savefig(f"{OUT}/shap_importance.png", dpi=130); plt.close(fig)

m.get_booster().save_model(f"{OUT}/qtrust_qr_xgb.json")
json.dump(dict(features=cols, threshold_best_f1=thr, T_verify=t_verify, T_review=t_review,
               best_iteration=int(m.best_iteration), category_median_train=cat_med,
               split=dict(train="days 0-62", validation="days 63-80", test="days 81-89"),
               data_status="SYNTHETIC: QR-Sim DZ generated by the Q-TRUST team. Not real Algerian transactions."),
          open(f"{OUT}/qtrust_qr_xgb_meta.json", "w"), indent=2)
print(f"\nDone in {time.time() - t0:.0f}s -> {OUT}/")
