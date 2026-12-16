"""Model and evaluation: the QR-Sim XGBoost model, its test results and its limits.

Every number here comes from reports/qrsim/evaluation.json, written by training/evaluate_qrsim.py.
The data is SYNTHETIC (QR-Sim DZ). The page says so wherever a number is shown.
"""
import os

import pandas as pd
import streamlit as st

from qtrust import config
from ui_common import get_engine, init_state, load_evaluation, pct

init_state()
engine = get_engine()
ev = load_evaluation()
REPORTS = os.path.join(config.REPORTS_DIR, "qrsim")

st.title("Model and evaluation")
st.caption("Q-TRUST QR-Sim XGBoost · synthetic Algerian QR payments · APPROVE, REVIEW and BLOCK")

info = engine.info()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Model", "XGBoost", help=info["algorithm"], border=True)
c2.metric("Features", len(info["features"]), help="All known before the payment is made.", border=True)
c3.metric("Trees used", info["trees_used"], border=True)
c4.metric("Training data", "Synthetic", help=info["data_status"], border=True)
st.warning("Synthetic data. These scores show how well the model learns the rules of the generator. They are "
           "not evidence of accuracy on real payments. A real pilot with labelled transactions is needed.",
           icon=":material/science:")

if ev is None:
    st.error("No evaluation report found. Run `training/evaluate_qrsim.py` after generating the data.",
             icon=":material/error:")
    st.stop()

st.subheader("Decision thresholds (chosen on validation data only)")
th = engine.policy.describe()
t1, t2, t3 = st.columns(3)
t1.metric("APPROVE", f"risk < {th['review_from']:.4f}", border=True)
t2.metric("REVIEW", f"{th['review_from']:.4f} ≤ risk < {th['block_from']:.4f}", border=True)
t3.metric("BLOCK", f"risk ≥ {th['block_from']:.4f}", help="A recommendation to hold the payment until an "
          "analyst decides. The prototype never moves or blocks money.", border=True)
st.caption(f"Re-checked by {'training/evaluate_qrsim.py'}: the thresholds match a recomputation on the "
           "validation window (days 63-80). The test window (days 81-89) was scored once.")

st.subheader("Model quality")
rows = []
for label, key in (("Validation (days 63-80)", "validation"),
                   ("Test, fraud rate as generated (~8%)", "test_fraud_rate_as_generated"),
                   ("Test, fraud rate resampled to 0.5% (realistic)", "test_fraud_rate_0.5pct_realistic")):
    m = ev["metrics"][key]
    rows.append({"window": label, "precision": round(m["precision"], 3), "recall": round(m["recall"], 3),
                 "F1": round(m["f1"], 3), "average precision (AP)": round(m["AP"], 3),
                 "ROC-AUC": round(m["ROC_AUC"], 3)})
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
st.caption("Precision depends on how rare fraud is. The same model is much less precise at 0.5% fraud, so both "
           "rows are shown. Average precision and ROC-AUC do not depend on the threshold.")

st.subheader("What the decisions do on the test window (C1 counts, kept apart)")
dec = pd.DataFrame(ev["c1_decisions_test"])
dec = dec.rename(columns={"decision": "decision", "payments": "payments", "share_of_payments": "share of payments",
                          "fraud": "frauds (synthetic label)", "legitimate": "legitimate payments",
                          "precision": "precision"})
dec["share of payments"] = dec["share of payments"].map(lambda x: pct(x))
dec["precision"] = dec["precision"].map(lambda x: pct(x))
st.dataframe(dec[["decision", "payments", "share of payments", "frauds (synthetic label)",
                  "legitimate payments", "precision"]], hide_index=True, width="stretch")
st.caption("A flagged payment (REVIEW or BLOCK) is a candidate for an analyst, not a confirmed fraud. The "
           "'frauds' column is the synthetic label, not a human finding.")

sim = ev["simulated_dispositions_test"]
with st.container(border=True):
    st.markdown("**SIMULATED analyst dispositions** (not real analyst work)")
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Flagged for review or block", sim["flagged_for_review_or_block"], border=True)
    s2.metric("Analyst marks fraud", sim["analyst_marks_fraud"],
              help=f"Of which truly fraud: {sim['of_which_truly_fraud']}", border=True)
    s3.metric("Analyst marks legitimate", sim["analyst_marks_legitimate"],
              help=f"Of which truly legitimate: {sim['of_which_truly_legitimate']}", border=True)
    s4.metric("Assumed analyst accuracy", pct(sim["analyst_accuracy_assumed"]), border=True)
    st.caption(sim["note"])

st.subheader("Trade-off: missed fraud against false alarms")
trade = pd.read_csv(os.path.join(REPORTS, "tradeoff_thresholds.csv")) if os.path.exists(
    os.path.join(REPORTS, "tradeoff_thresholds.csv")) else None
if trade is not None:
    view = trade.copy()
    view["flagged share"] = view["flagged_share"].map(pct)
    view["precision"] = view["precision"].map(pct)
    view["recall"] = view["recall"].map(pct)
    view["threshold"] = view["threshold"].map(lambda x: f"{x:.4f}")
    st.dataframe(view[["threshold", "window", "flagged share", "precision", "recall"]], hide_index=True,
                 width="stretch")
st.caption("Lower thresholds catch more fraud and flag more legitimate payments. The chosen thresholds keep the "
           "two decisions to a small share of payments. Every row is measured on the synthetic data.")

st.subheader("Charts")
g1, g2 = st.columns(2)
for col, name, cap in ((g1, "pr_curve_test.png", "Precision-recall curve, test window"),
                       (g2, "confusion_matrix_test.png", "Confusion matrix at the BLOCK threshold")):
    path = os.path.join(REPORTS, name)
    if os.path.exists(path):
        col.image(path, caption=cap, width="stretch")

st.subheader("Data and limits")
st.markdown(
    "- **Synthetic.** QR-Sim DZ is generated by `training/generate_qrsim_dz.py` (seed 2026). No row comes from a bank, "
    "BaridiMob, Algérie Poste or a real customer.\n"
    "- **The model learns the generator's rules.** The fraud patterns are assumptions written by the team. "
    "High scores are expected on this data.\n"
    "- **Not validated on real transactions.** A pilot with labelled, real payments is the next step.\n"
    "- **Simulated dispositions are not analyst work.** They only show how the queue numbers are counted.\n"
    "- Full data card: `docs/DATA_QRSIM.md`."
)
