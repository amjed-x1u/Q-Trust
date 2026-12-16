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
from ui_common import decision_badge, fmt_score, get_engine, init_state

init_state()
st.title("Hard case: a burst of small payments from a new device")
st.caption("Synthetic, fictional identifiers. The point is the analyst's view of a borderline case, not a verdict.")

col_a, col_b = st.columns(2)
scenario_runs = {}
for label, code, col in (("Scenario A: clear case", "A", col_a), ("Scenario B: hard case", "B", col_b)):
    with col:
        with st.container(border=True):
            st.subheader(label)
            st.write("A: new phone, new unregistered receiver with an unsigned QR, six payments in twelve minutes."
                     if code == "A" else
                     "B: the same burst from the new phone, to a registered signed shop the payer has paid for "
                     "thirty days.")
            if st.button(f"Run scenario {code}", key=f"run_{code}", type="primary",
                         icon=":material/play_arrow:"):
                st.session_state[f"hard_{code}"] = hard_case(QRSimEngine(history=HistoryStore(":memory:")), code)
            runs = st.session_state.get(f"hard_{code}")
            if runs:
                rows = [{"payment": r["n"], "amount (DZD)": r["amount_dzd"], "decision": r["decision"],
                         "risk score": round(r["risk_score"], 4)} for r in runs]
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
                st.bar_chart(pd.DataFrame({"risk score": [r["risk_score"] for r in runs]},
                                          index=[f"#{r['n']}" for r in runs]), height=180)
                blocked = sum(1 for r in runs if r["decision"] == "BLOCK")
                st.markdown(f"**{blocked} of {len(runs)} payments recommended for BLOCK.**")

for code in ("A", "B"):
    runs = st.session_state.get(f"hard_{code}")
    if runs:
        st.subheader(f"Reasons, scenario {code}, payment 1 and payment {len(runs)}")
        for r in (runs[0], runs[-1]):
            st.markdown(f"**Payment {r['n']}** · {decision_badge(r['decision'])} · risk {fmt_score(r['risk_score'])}")
            for reason in r["reasons"]:
                st.write("- " + reason)

st.info("Scenario B shows the trade-off: a burst is a signal, and a registered signed shop with a long history "
        "is a counter-signal. The thresholds were chosen on validation data, so the model can miss a burst like "
        "this one. Reviewing borderline cases is what the analyst queue is for.", icon=":material/info:")
