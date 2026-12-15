import os

import pandas as pd
import streamlit as st

from qtrust_engine import BASE
from ui_common import get_service, is_v3

service = get_service()
if not is_v3(service):
    from qtrust_service_v3 import ModelV3
    model = ModelV3()
else:
    model = service.model
meta = model.meta
pol = model.policy
REP = os.path.join(BASE, "reports")

st.title("Model v3: XGBoost trained on Kaggle")
st.caption("Synthetic data: PaySim (6.36 M transactions) localized to the Algerian context (DZD amounts, "
           "Algiers time, BaridPay limits). It is not real Algerian data. Every figure below comes from the "
           "Kaggle run; the test window was used once.")

m1, m2, m3, m4 = st.columns(4)
m1.metric("Algorithm", "XGBoost", help=f"xgboost {meta['xgboost_version']}, binary:logistic", border=True)
m2.metric("Trees used", meta["best_iteration"] + 1, help="Early stopping on validation AUC-PR.", border=True)
m3.metric("Features", len(model.feature_names), border=True)
m4.metric("DZD scaling factor", f"{meta['dzd_scaling_factor']:.4f}",
          help="Makes the average PaySim payment equal the public Algerian QR average (826.84 DZD, GIE Monetique 2025).",
          border=True)

st.subheader("Time-based split (70 / 20 / 10)")
sp = meta["split"]
st.dataframe(pd.DataFrame([
    {"Window": "Train", "Steps (hours)": f"{sp['train'][0]}-{sp['train'][1]}", "Rows": "4,463,587", "Frauds": "3,643"},
    {"Window": "Validation", "Steps (hours)": f"{sp['validation'][0]}-{sp['validation'][1]}", "Rows": "1,292,533", "Frauds": "818"},
    {"Window": "Test", "Steps (hours)": f"{sp['test'][0]}-{sp['test'][1]}", "Rows": "606,500", "Frauds": "3,752"},
]), hide_index=True, width="stretch")
st.caption("Split by time, never at random: the model is always tested on hours that come after its training data.")

st.subheader("Three-level decision policy")
t1, t2, t3 = st.columns(3)
t1.metric("T_verify", f"{pol.t_verify:.6f}", help="Validation recall 80 %.", border=True)
t2.metric("T_review", f"{pol.t_review:.6f}", help="Validation recall 60 %.", border=True)
t3.metric("BLOCK", "Disabled", border=True)
order = {"APPROVE": 0, "VERIFY": 1, "REVIEW": 2}
rows = sorted(meta["test_three_level"], key=lambda r: order[r["decision"]])
st.dataframe(pd.DataFrame([{
    "Decision": r["decision"], "Transactions": f"{r['transactions']:,}", "Share of transactions": f"{r['share_tx_%']:.3f} %",
    "Frauds": f"{r['frauds']:,}", "Share of all frauds": f"{r['share_frauds_%']:.1f} %",
    "Precision": f"{r['precision_%']:.1f} %",
} for r in rows]), hide_index=True, width="stretch")
st.caption("Test window. REVIEW catches most frauds with about 1 in 2 alerts correct; VERIFY adds a light customer "
           "confirmation. About 18 % of synthetic frauds remain undetected (APPROVE): the model is one layer, not the whole defence.")

st.subheader("What the model reads")
st.dataframe(pd.DataFrame({"Feature": model.feature_names}), hide_index=True, width="stretch", height=280)
dropped = meta["dropped_features"]
st.markdown(
    "**Removed on purpose.** Sender-balance features ("
    + ", ".join(f"`{f}`" for f in dropped["sender_balance"])
    + "): in PaySim, 97.8 % of frauds empty the sender's account and 0.00 % of legitimate transfers do, so these "
    "features gave a perfect but meaningless score (a simulator artifact). Calendar features ("
    + ", ".join(f"`{f}`" for f in dropped["calendar"])
    + "): they depend on the arbitrary start date given to the synthetic data. Outcome fields "
    "(`newbalanceOrig`, `newbalanceDest`, `isFlaggedFraud`) are never used.")

st.subheader("Global importance (mean |SHAP|, computed on Kaggle)")
imp = meta["shap_global_importance"]
names = list(imp)[:12]
st.echarts_chart({
    "tooltip": {"trigger": "axis"},
    "grid": {"left": 200, "right": 30, "top": 10, "bottom": 30},
    "xAxis": {"type": "value", "name": "mean |SHAP|"},
    "yAxis": {"type": "category", "inverse": True, "data": names},
    "series": [{"type": "bar", "data": [round(imp[n], 4) for n in names], "itemStyle": {"color": "#4F7CFF"}}],
}, height=380, alt="Bar chart of the twelve most important features of model v3.")

st.subheader("v2 vs v3 (why calendar features were removed)")
cmp_rows = meta["comparison_v2_v3"]
st.dataframe(pd.DataFrame([{
    "Model": c["model"], "Validation AP": f"{c['val_AP']:.3f}", "Test AP": f"{c['test_AP']:.3f}",
    "Test ROC-AUC": f"{c['test_ROC_AUC']:.3f}", "T_verify": f"{c['T_verify']:.4f}", "T_review": f"{c['T_review']:.4f}",
} for c in cmp_rows]), hide_index=True, width="stretch")

with st.expander("Kaggle evaluation charts of v2 (same split, 25 features)", expanded=False):
    st.caption("These charts were produced for v2 before the calendar features were removed. They show the method "
               "(confusion matrix, PR/ROC, threshold and learning curves); v3 figures are in the tables above.")
    for name, title in (("confusion_matrix.png", "Confusion matrices"), ("pr_roc_curves.png", "PR and ROC curves"),
                        ("threshold_curve.png", "Precision / recall / F1 against the threshold"),
                        ("learning_curve.png", "Learning curves (train vs validation)")):
        path = os.path.join(REP, "v2_kaggle", name)
        if os.path.exists(path):
            st.image(path, caption=f"v2: {title}")
    st.caption("Accuracy is not used to judge the model: with 0.06 % fraud, predicting 'legitimate' for everything "
               "already scores 99.94 %.")

st.subheader("Known limits")
st.markdown("""
- PaySim contains **no fraud in QR payments (PAYMENT)**: the model never flags a merchant QR payment. QR replacement is
  handled by the signed-QR integrity layer, not by this model.
- Receivers who get many payments look *less* risky in PaySim (fraud receivers are usually new). A real deployment
  would need real labelled data to learn mule-account patterns.
- Synthetic data only. Not validated on real Algerian transactions.
""")
