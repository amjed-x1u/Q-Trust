import pandas as pd
import streamlit as st

from ui_common import load_card, get_legacy_service as get_service

card = load_card()
service = get_service()
pol = service.model.policy

st.title("Model intelligence (legacy Student DZ)")
st.caption("What the model is, what it reads, how it was trained, and where it fails.")

m1, m2, m3, m4 = st.columns(4)
m1.metric("Model", card["model_name"], border=True)
m2.metric("Version", card["version"], border=True)
m3.metric("Architecture", "Decision tree", help="DecisionTreeRegressor distilled from a gradient-boosting teacher.", border=True)
m4.metric("Tree size", f"depth {card['tree']['depth']} · {card['tree']['leaves']:,} leaves", border=True)

st.subheader("Decision thresholds")
t1, t2, t3 = st.columns(3)
t1.metric("T_review", f"{pol.t_review:.10f}", help="Chosen on validation: lowest false-positive threshold with recall ≥ 0.90.", border=True)
t2.metric("T_block", "Disabled", help="No validated blocking threshold. See the policy file and the model card.", border=True)
t3.metric("Decision levels in use", "APPROVE · REVIEW", border=True)
st.markdown("- **APPROVE**: score below T_review.\n"
            "- **REVIEW**: score at or above T_review. A verification request, not a fraud finding.\n"
            "- **BLOCK**: defined in the architecture but disabled. It will be a policy action only after a cost model "
            "and validation support it. It is never a confirmed-fraud label.")

left, right = st.columns(2)
with left:
    st.subheader("Input features (available before the transaction)")
    st.dataframe(pd.DataFrame({
        "Input": ["amount", "type", "oldbalanceOrg", "oldbalanceDest"],
        "Meaning": ["Transaction amount in DZD", "PAYMENT, TRANSFER, CASH_OUT, CASH_IN or DEBIT",
                    "Sender balance before the transaction", "Receiver balance before the transaction"],
    }), hide_index=True, width="stretch")
    st.markdown("**Excluded on purpose:** `newbalanceOrig`, `newbalanceDest` (they reveal the outcome), "
                "`isFlaggedFraud`, `nameOrig`, `nameDest`, `step`. Fraud labels are never inputs.")
with right:
    st.subheader("Internal features (12)")
    st.dataframe(pd.DataFrame({"Feature": service.model.feature_names}), hide_index=True, width="stretch")

st.subheader("Feature importance (whole training model)")
imp = card["feature_importances"]
st.echarts_chart({
    "tooltip": {"trigger": "axis"},
    "grid": {"left": 230, "right": 30, "top": 10, "bottom": 30},
    "xAxis": {"type": "value", "name": "Share of impurity reduction"},
    "yAxis": {"type": "category", "inverse": True, "data": list(imp.keys())},
    "series": [{"type": "bar", "data": [round(v, 4) for v in imp.values()], "itemStyle": {"color": "#4F7CFF"}}],
}, height=360, alt="Bar chart of the share of impurity reduction for each of the 12 internal features.")
st.caption("This is a global view of the whole tree. A single transaction's explanation is on the "
           "Transaction risk assessment page, based on its own decision path.")

st.subheader("Dataset provenance")
d = card["data"]
st.markdown(f"""
- **Status:** {d['status']}.
- **Generator:** `training/qtrust_dz_simulator.py`, 1,000,000 rows, fraud rate 0.2 %, seed 2026.
- **File:** `{d['file']}` (regenerated and verified: SHA-256 `{d['sha256']}`).
- **Real data:** none. No real Algerian or QR transaction was used.
- **Calibration:** the QR mean (≈ 827 DZD), the 100 DZD minimum and the 500,000 DZD daily ceiling come from public
  sources. Fraud scenarios, the fraud rate and most balances are **assumptions**.
""")

st.subheader("Chronological split (no future data in training)")
rows = [{"Window": k, "Steps": f"{v['steps'][0]}–{v['steps'][1]}", "Rows": f"{v['rows']:,}", "Frauds": f"{v['frauds']:,}",
         "Used for": {"train": "Teacher and student fit", "distill": "Student fit (soft targets)",
                      "validation": "Threshold selection only", "test": "Final report only"}[k]}
        for k, v in d["splits"].items()]
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

st.subheader("Limitations")
for item in card.get("limitations", []):
    st.markdown(f"- {item}")
