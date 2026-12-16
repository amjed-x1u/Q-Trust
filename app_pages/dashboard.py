"""Dashboard: what the system flagged, what an analyst confirmed, and how well the model did on test data.

Counts kept apart (C1): flagged for review or block (a candidate caught by the system) is not the same as
fraud confirmed after human review. The model metrics come from the synthetic test window.
"""
import datetime as dt

import pandas as pd
import streamlit as st

from qtrust.workflow import summary
from qtrust import config
from ui_common import get_engine, init_state, load_evaluation, pct

init_state()
engine = get_engine()
ev = load_evaluation()
store = st.session_state["store"]
s = summary(store)
flagged_session = s["decisions"]["REVIEW"] + s["decisions"]["BLOCK"]

st.markdown(
    f"""<div class="q-hero">
      <div class="q-kicker">{dt.datetime.now().strftime('%A %d %B %Y')}</div>
      <div class="q-name">Q-TRUST · instant QR payment risk</div>
      <div class="q-sub">Approve the low-risk payments, send the doubtful ones to an analyst, hold the high-risk
      ones until they are checked. The model is trained on synthetic Algerian QR payments.</div>
      <span class="q-pill">Synthetic training data</span> <span class="q-pill">Recommendations only</span>
    </div>""", unsafe_allow_html=True)

st.write("")
k1, k2, k3, k4 = st.columns(4)
k1.metric("Payments assessed", s["total"], help="This browser session.", border=True)
k2.metric("Flagged for review or block", flagged_session,
          help="Candidate cases caught by the system. Not a confirmed fraud.", border=True)
k3.metric("Confirmed fraud (analyst)", s["confirmed_fraud"], help="Only an analyst disposition counts.", border=True)
k4.metric("False alarms (analyst)", s["legitimate"], help="Flagged, then judged legitimate by an analyst.", border=True)

st.subheader("Model on the test window (synthetic data)")
if ev is None:
    st.info("No evaluation report yet. Run `training/evaluate_qrsim.py` to create it.", icon=":material/info:")
else:
    m = ev["metrics"]["test_fraud_rate_as_generated"]
    r = ev["metrics"]["test_fraud_rate_0.5pct_realistic"]
    e1, e2, e3, e4 = st.columns(4)
    e1.metric("Average precision (test)", f"{m['AP']:.3f}", border=True)
    e2.metric("ROC-AUC (test)", f"{m['ROC_AUC']:.3f}", border=True)
    e3.metric("Precision at 0.5% fraud", pct(r["precision"]), help="Precision falls as fraud gets rarer. "
              "Real fraud is rarer than the 8% in the synthetic data.", border=True)
    flagged_row = [x for x in ev["c1_decisions_test"] if x["decision"].startswith("FLAGGED")][0]
    e4.metric("Flagged share of payments (test)", pct(flagged_row["share_of_payments"]), border=True)
    st.caption("Synthetic data: these numbers show how well the model learns the generator's rules. "
               "They are not performance on real payments. Details: Model and evaluation.")

st.subheader("Decisions in this session")
if s["total"] == 0:
    st.caption("No payments assessed yet. Try **Assess a payment** or the **Hard case** demo.")
else:
    chart = pd.DataFrame({"cases": [s["decisions"][d] for d in ("APPROVE", "REVIEW", "BLOCK")]},
                         index=["APPROVE", "REVIEW", "BLOCK"])
    st.bar_chart(chart, height=220)

st.caption(config.DISCLAIMER_EN)
