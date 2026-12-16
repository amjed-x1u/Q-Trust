"""Hard case demo (C1): a burst of small payments from a new device.

Scenario A is clear: new phone, new unregistered receiver with an unsigned QR, all payments blocked.
Scenario B is hard: the same burst from the new phone, to a registered, signed shop the payer has used for
thirty days. The model keeps the risk below the block threshold, and the reasons still show the burst.
The page shows that trade-off. It does not claim the model is right in either case.

Every payment is scored on the history of the previous ones, and then recorded, as in production. The demo
runs on a fresh in-memory history each time, so it does not change the real payment history.
"""
import pandas as pd
import streamlit as st

from qtrust.demo import hard_case
from qtrust.engine import QRSimEngine
from qtrust.history import HistoryStore
from ui_common import decision_badge, fmt_score, init_state, t

init_state()
st.title(t("hc.title"))
st.caption(t("hc.caption"))

col_a, col_b = st.columns(2)
for code, col in (("A", col_a), ("B", col_b)):
    with col:
        with st.container(border=True):
            st.subheader(t("hc.scenario_" + code))
            st.write(t("hc.desc_" + code))
            if st.button(t("hc.run", code=code), key=f"run_{code}", type="primary",
                         icon=":material/play_arrow:"):
                st.session_state[f"hard_{code}"] = hard_case(QRSimEngine(history=HistoryStore(":memory:")), code)
            runs = st.session_state.get(f"hard_{code}")
            if runs:
                rows = [{t("hc.col_payment"): r["n"], t("hc.col_amount"): r["amount_dzd"],
                         t("hc.col_decision"): r["decision"], t("hc.col_score"): round(r["risk_score"], 4)}
                        for r in runs]
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
                st.bar_chart(pd.DataFrame({t("hc.col_score"): [r["risk_score"] for r in runs]},
                                          index=[f"#{r['n']}" for r in runs]), height=180)
                blocked = sum(1 for r in runs if r["decision"] == "BLOCK")
                st.markdown(f"**{t('hc.blocked_count', blocked=blocked, total=len(runs))}**")

for code in ("A", "B"):
    runs = st.session_state.get(f"hard_{code}")
    if runs:
        st.subheader(t("hc.reasons_title", code=code, last=len(runs)))
        for r in (runs[0], runs[-1]):
            st.markdown(f"**{t('hc.payment')} {r['n']}** · {decision_badge(r['decision'])} · "
                        f"{t('hc.risk')} {fmt_score(r['risk_score'])}")
            for reason in r["reasons"]:
                st.write("- " + reason)

st.info(t("hc.tradeoff"), icon=":material/info:")
