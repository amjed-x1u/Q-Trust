import os

import pandas as pd
import streamlit as st

from ui_common import load_evaluation_report, REPORTS_DIR, load_card, pct, TYPE_LABELS

report = load_evaluation_report()
card = load_card()

st.title("Model performance (legacy Student DZ)")
st.caption("Synthetic data only. Each figure is labelled with its window and threshold. "
           "Validation was used to choose thresholds. Test is reported once and was not used for selection.")

if report is None:
    st.error("reports/evaluation_report.json is missing. Run training/evaluate_and_benchmark.py to create it.")
    st.stop()

val = report["student_dz"]["validation"]
test = report["student_dz"]["test"]
thr = report["threshold_policy"]["t_review"]
rep = report["reproduction_check"]
if rep["match"]:
    st.success("Reproduction check passed: the shipped model reproduces the recorded test confusion matrix and "
               "average precision on the regenerated, SHA-256-verified dataset.", icon=":material/verified:")
else:
    st.error("Reproduction check failed. Do not use these figures until the cause is found.", icon=":material/error:")


def metrics_table(m):
    return pd.DataFrame([{
        "Precision": pct(m["precision"]), "Recall": pct(m["recall"]), "F1": f"{m['F1']:.3f}",
        "Average precision (PR-AUC)": f"{m['AP_PR_AUC']:.3f}", "ROC-AUC": f"{m['ROC_AUC']:.3f}",
        "FPR": pct(m["FPR"]), "FNR": pct(m["FNR"]), "Alert rate": pct(m["alert_rate"]),
        "Threshold": f"{m['threshold']:.6f}",
    }])


st.subheader("Student DZ, deployed model")
st.markdown("**Validation window** (steps 431–495, 83,535 rows, 154 frauds). Used to choose T_review.")
st.dataframe(metrics_table(val), hide_index=True, width="stretch")
st.markdown("**Test window** (steps 496–744, 337,000 rows, 665 frauds). Reported once.")
st.dataframe(metrics_table(test), hide_index=True, width="stretch")

c1, c2 = st.columns(2)
with c1:
    st.markdown("**Confusion matrix, test (T_review)**")
    cm = test["confusion_matrix"]
    st.dataframe(pd.DataFrame(
        [[f"{cm['TN']:,}", f"{cm['FP']:,}"], [f"{cm['FN']:,}", f"{cm['TP']:,}"]],
        index=["Actual legitimate", "Actual fraud"], columns=["Predicted APPROVE", "Predicted REVIEW"]),
        width="stretch")
    st.caption(f"{cm['FP']:,} false positives: legitimate transactions sent to REVIEW. "
               f"{cm['FN']:,} false negatives: missed frauds.")
with c2:
    st.markdown("**Confusion matrix, validation (T_review)**")
    cv = val["confusion_matrix"]
    st.dataframe(pd.DataFrame(
        [[f"{cv['TN']:,}", f"{cv['FP']:,}"], [f"{cv['FN']:,}", f"{cv['TP']:,}"]],
        index=["Actual legitimate", "Actual fraud"], columns=["Predicted APPROVE", "Predicted REVIEW"]),
        width="stretch")

img1, img2 = st.columns([3, 2])
pr_path = os.path.join(REPORTS_DIR, "pr_curve_test.png")
cm_path = os.path.join(REPORTS_DIR, "confusion_matrix_test.png")
if os.path.exists(pr_path):
    img1.image(pr_path, caption="Precision-recall curve, test window (synthetic)",
               alt="Precision-recall curve on the synthetic test window, above a no-skill baseline.", width="stretch")
if os.path.exists(cm_path):
    img2.image(cm_path, caption="Confusion matrix, test window (synthetic)",
               alt="Confusion matrix on the synthetic test window with true and false counts.", width="stretch")

st.subheader("Model comparison (identical chronological splits)")
st.caption("Alternatives trained on train + distill hard labels. Each threshold is chosen on validation for recall ≥ 0.90. "
           "Test figures are reported only.")
bm = report.get("benchmark", {})
rows = []
for name, label in [("student_dz_deployed", "Student DZ (deployed)"), ("logistic_regression", "Logistic regression"),
                    ("decision_tree_depth14", "Decision tree (depth 14)"), ("random_forest_100", "Random forest (100 trees)"),
                    ("hist_gradient_boosting", "HistGradientBoosting")]:
    if name not in bm:
        continue
    t = bm[name]["test"]
    rows.append({
        "Model": label,
        "Avg precision (test)": f"{t['AP_PR_AUC']:.3f}",
        "ROC-AUC": f"{t['ROC_AUC']:.3f}",
        "Recall": pct(t["recall"]), "Precision": pct(t["precision"]),
        "False positives": f"{t['confusion_matrix']['FP']:,}",
        "Missed frauds": f"{t['confusion_matrix']['FN']:,}",
        "Fit time (s)": "n/a" if "fit_seconds" not in bm[name] else f"{bm[name]['fit_seconds']:.1f}",
        "Inference (ms/row, batch)": "n/a" if bm[name].get("batch_inference_ms_per_row") is None else f"{bm[name]['batch_inference_ms_per_row']:.4f}",
    })
if rows:
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.markdown("Decision: **Student DZ stays the deployed model.** Random forest and HistGradientBoosting have slightly "
                "higher average precision, but the gap is small and they do not give a single decision path for each "
                "transaction. Logistic regression is clearly weaker. The decision tree matches the deployed model on "
                "explainability but has lower recall.")
else:
    st.info("Benchmark not included in this report. Run training/evaluate_and_benchmark.py without --skip-benchmark.")

st.subheader("Precision and recall trade-off (thresholds chosen on validation)")
trade = []
for x in report["precision_recall_tradeoff"]:
    trade.append({
        "Validation recall target": pct(x["val_recall_target"]),
        "Threshold": f"{x['validation']['threshold']:.6f}",
        "Validation recall": pct(x["validation"]["recall"]),
        "Test precision": pct(x["test_reported_only"]["precision"]),
        "Test recall": pct(x["test_reported_only"]["recall"]),
        "Test false positives": f"{x['test_reported_only']['confusion_matrix']['FP']:,}",
        "Test alert rate": pct(x["test_reported_only"]["alert_rate"]),
    })
st.dataframe(pd.DataFrame(trade), hide_index=True, width="stretch")
st.caption("Lower thresholds catch more fraud and create many more alerts. The 90 % recall target is the deployed choice.")

st.subheader("Performance by transaction type and scenario (test)")
fa = report["false_positive_analysis_test"]
t1, t2 = st.columns(2)
with t1:
    st.markdown("**Alert rate by type**")
    alert_rates = card["results"]["student_dz"].get("test_alert_rate_by_type", {})
    st.echarts_chart({
        "tooltip": {"trigger": "axis", "valueFormatter": "{value}"},
        "grid": {"left": 60, "right": 16, "top": 16, "bottom": 40},
        "xAxis": {"type": "category", "data": list(alert_rates.keys())},
        "yAxis": {"type": "value", "axisLabel": {"formatter": "{value}"}},
        "series": [{"type": "bar", "data": [round(100 * v, 2) for v in alert_rates.values()],
                    "itemStyle": {"color": "#4F7CFF"}}],
    }, height=260, alt="Bar chart of the percentage of transactions sent to REVIEW, per transaction type, on the test window.")
with t2:
    st.markdown("**Recall by fraud scenario (test)**")
    sc = card["results"]["student_dz"]["test_recall_by_scenario"]
    st.dataframe(pd.DataFrame([{"Scenario": k.replace("_", " "), "Detected": f"{v['detected']} / {v['frauds']}",
                                "Recall": pct(v["detected"] / v["frauds"])} for k, v in sc.items()]),
                 hide_index=True, width="stretch")
    st.caption("QR swap is the hardest scenario: the model cannot see whether the receiver is a merchant or a person.")

st.subheader("Why false positives occur (test, descriptive only)")
st.markdown(f"Total false positives: **{fa['total_false_positives']:,}** of {fa['legitimate_transactions']:,} legitimate test transactions.")
by_type = pd.DataFrame([{"Type": TYPE_LABELS[k].split(" (")[0], "False positives": v["false_positives"],
                         "Share of false positives": pct(v["share_of_all_fp"]),
                         "FP rate within type": pct(v["fp_rate_within_type"])} for k, v in fa["by_type"].items()])
st.dataframe(by_type, hide_index=True, width="stretch")
amt = pd.DataFrame([{"Amount range (DZD)": k, "Legitimate": v["legit"], "False positives": v["false_positives"],
                     "FP rate": pct(v["fp_rate"])} for k, v in fa["by_amount_dzd"].items()])
st.dataframe(amt, hide_index=True, width="stretch")
st.markdown("""
**Reading the pattern (measured on the test window).** Most false positives are legitimate **QR payments of
1,000–5,000 DZD**. In the synthetic generator, every legitimate QR payment pays a merchant whose balance is zero,
so the zero-receiver signal cannot separate QR payments from QR-swap fraud. Amount is the only separating signal:
QR-swap fraud has a median of about 3,300 DZD (55 % of cases in the 1k–5k band), while legitimate QR payments have a
median of about 500 DZD (23 % in that band). The model has no merchant identity, recipient history or velocity data,
so overlapping cases remain. Reducing false positives needs new inputs (see the architecture page). Moving the threshold
alone only trades recall for precision.
""")

st.subheader("Candidate BLOCK thresholds (analysis only, NOT enabled)")
st.warning("These thresholds are shown to document the trade-off. None is validated for blocking, and T_block stays disabled.",
           icon=":material/block:")
cand = []
for k, v in report["candidate_block_thresholds"].items():
    if "validation" not in v:
        cand.append({"Target": k, "Result": v.get("note", "")})
        continue
    cand.append({"Target": k, "Threshold (validation)": f"{v['validation']['threshold']:.4f}",
                 "Validation precision": pct(v["validation"]["precision"]),
                 "Test precision": pct(v["test_reported_only"]["precision"]),
                 "Test recall": pct(v["test_reported_only"]["recall"]),
                 "Test false positives": f"{v['test_reported_only']['confusion_matrix']['FP']:,}"})
st.dataframe(pd.DataFrame(cand), hide_index=True, width="stretch")
st.caption(f"Run environment: Python {report['environment']['python']}, scikit-learn {report['environment']['sklearn']}, "
           f"numpy {report['environment']['numpy']}. Portable-engine latency: mean "
           f"{report['latency_ms_portable_engine']['mean']:.3f} ms, p95 {report['latency_ms_portable_engine']['p95']:.3f} ms per transaction.")
